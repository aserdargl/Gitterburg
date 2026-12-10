//! Native evaluator for the mathematical notation used by Custom Field.
use rayon::prelude::*;
use regex::Regex;
use std::collections::HashMap;
use std::sync::LazyLock;

static TOKEN: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"(?i)\s+|(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?|[a-z_][a-z_0-9]*|\*\*|==|!=|<=|>=|[+*/%^(),\[\]<>-]").unwrap()
});
static DECLARATION: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"(?i)^\s*[a-z_]\w*(?:\s*\([^=<>!]*\))?\s*=(?:[^=]|$)").unwrap());
const FUNCTIONS: &[&str] = &[
    "sin", "cos", "tan", "arcsin", "arccos", "arctan", "sinh", "cosh", "tanh", "abs", "exp",
    "sqrt", "log", "log10", "minimum", "maximum", "where",
];

fn normalize(text: &str, params: &HashMap<String, f64>) -> Result<Vec<String>, String> {
    let text = if DECLARATION.is_match(text) {
        text.split_once('=').unwrap().1
    } else {
        text
    };
    let mut out = Vec::new();
    let mut end = 0;
    let mut previous_value = false;
    for m in TOKEN.find_iter(text) {
        if m.start() != end {
            return Err("Unexpected character in equation".into());
        }
        end = m.end();
        let tok = m.as_str();
        if tok.trim().is_empty() {
            continue;
        }
        let lower = tok.to_ascii_lowercase();
        let word = tok.as_bytes()[0].is_ascii_alphabetic() || tok.starts_with('_');
        let number = tok.as_bytes()[0].is_ascii_digit() || tok.starts_with('.');
        let open = tok == "(" || tok == "[";
        let function = FUNCTIONS.contains(&lower.as_str());
        if previous_value && (word || open) {
            out.push("*".to_owned());
        }
        if word {
            let name = match lower.as_str() {
                "x" | "y" | "z" | "pi" | "e" => lower.as_str(),
                "arcsin" => "asin",
                "arccos" => "acos",
                "arctan" => "atan",
                "minimum" => "min",
                "maximum" => "max",
                "log" => "natural_log",
                "log10" => "log",
                _ if function => lower.as_str(),
                _ if params.contains_key(tok) => tok,
                _ => return Err(format!("Unknown equation symbol: {tok}")),
            };
            out.push(name.to_owned());
        } else {
            out.push(
                match tok {
                    "[" => "(",
                    "]" => ")",
                    "**" => "^",
                    _ => tok,
                }
                .to_owned(),
            );
        }
        previous_value = number || (word && !function) || matches!(tok, ")" | "]");
    }
    if end != text.len() || out.is_empty() {
        return Err("Invalid custom equation".into());
    }
    Ok(out)
}

enum Op {
    Constant(f64),
    Axis(usize),
    Unary(fn(f64) -> f64, usize),
    Binary(fn(f64, f64) -> f64, usize, usize),
    Where(usize, usize, usize),
}

struct Parser<'a> {
    tokens: &'a [String],
    cursor: usize,
    params: &'a HashMap<String, f64>,
    program: Vec<Op>,
}

type Binary = fn(f64, f64) -> f64;

fn operator(token: &str) -> Option<(u8, u8, Binary)> {
    // The exponent binds on the right, and more tightly than unary minus.
    Some(match token {
        "==" => (1, 2, |a, b| f64::from(a == b)),
        "!=" => (1, 2, |a, b| f64::from(a != b)),
        "<" => (1, 2, |a, b| f64::from(a < b)),
        "<=" => (1, 2, |a, b| f64::from(a <= b)),
        ">" => (1, 2, |a, b| f64::from(a > b)),
        ">=" => (1, 2, |a, b| f64::from(a >= b)),
        "+" => (3, 4, |a, b| a + b),
        "-" => (3, 4, |a, b| a - b),
        "*" => (5, 6, |a, b| a * b),
        "/" => (5, 6, |a, b| a / b),
        "%" => (5, 6, |a, b| a - b * (a / b).floor()),
        "^" => (9, 8, f64::powf),
        _ => return None,
    })
}

impl Parser<'_> {
    fn emit(&mut self, op: Op) -> usize {
        self.program.push(op);
        self.program.len() - 1
    }
    fn accept(&mut self, token: &str) -> bool {
        if self.tokens.get(self.cursor).is_some_and(|s| s == token) {
            self.cursor += 1;
            true
        } else {
            false
        }
    }
    fn close(&mut self) -> Result<(), String> {
        if self.accept(")") {
            Ok(())
        } else {
            Err("Missing closing parenthesis".into())
        }
    }
    fn expression(&mut self, min_binding: u8, depth: usize) -> Result<usize, String> {
        if depth > 128 {
            return Err("Equation nesting exceeds 128 levels".into());
        }
        let token = self
            .tokens
            .get(self.cursor)
            .ok_or("Missing operand")?
            .as_str();
        self.cursor += 1;
        let mut left = match token {
            "+" => self.expression(7, depth + 1)?,
            "-" => {
                let a = self.expression(7, depth + 1)?;
                self.emit(Op::Unary(|v| -v, a))
            }
            "(" => {
                let a = self.expression(0, depth + 1)?;
                self.close()?;
                a
            }
            "x" | "y" | "z" => self.emit(Op::Axis((token.as_bytes()[0] - b'x') as usize)),
            "pi" => self.emit(Op::Constant(std::f64::consts::PI)),
            "e" => self.emit(Op::Constant(std::f64::consts::E)),
            name if self.accept("(") => {
                let mut args = vec![self.expression(0, depth + 1)?];
                while self.accept(",") {
                    args.push(self.expression(0, depth + 1)?);
                }
                self.close()?;
                let op = match (name, args.as_slice()) {
                    ("where", [c, a, b]) => Op::Where(*c, *a, *b),
                    ("min", [a, b]) => Op::Binary(f64::min, *a, *b),
                    ("max", [a, b]) => Op::Binary(f64::max, *a, *b),
                    (name, [a]) => {
                        let f: fn(f64) -> f64 = match name {
                            "sin" => f64::sin,
                            "cos" => f64::cos,
                            "tan" => f64::tan,
                            "asin" => f64::asin,
                            "acos" => f64::acos,
                            "atan" => f64::atan,
                            "sinh" => f64::sinh,
                            "cosh" => f64::cosh,
                            "tanh" => f64::tanh,
                            "exp" => f64::exp,
                            "abs" => f64::abs,
                            "sqrt" => f64::sqrt,
                            "natural_log" => f64::ln,
                            "log" => f64::log10,
                            _ => return Err(format!("Invalid function call: {name}")),
                        };
                        Op::Unary(f, *a)
                    }
                    _ => return Err(format!("Invalid arguments for {name}")),
                };
                self.emit(op)
            }
            _ => {
                let v = self
                    .params
                    .get(token)
                    .copied()
                    .or_else(|| token.parse().ok())
                    .ok_or_else(|| format!("Expected an operand, got {token}"))?;
                self.emit(Op::Constant(v))
            }
        };
        while let Some((lb, rb, op)) = self.tokens.get(self.cursor).and_then(|s| operator(s)) {
            if lb < min_binding {
                break;
            }
            self.cursor += 1;
            let right = self.expression(rb, depth + 1)?;
            left = self.emit(Op::Binary(op, left, right));
        }
        Ok(left)
    }
}

pub(crate) fn evaluate(
    text: &str,
    parameters: &str,
    axes: [&[f32]; 3],
) -> Result<Vec<f32>, String> {
    let mut params = HashMap::new();
    for line in parameters
        .split([';', '\n'])
        .map(str::trim)
        .filter(|s| !s.is_empty() && !s.starts_with('#'))
    {
        let (name, value) = line.split_once('=').ok_or("Expected name=value")?;
        let name = name.trim();
        let valid = name
            .chars()
            .enumerate()
            .all(|(i, c)| c == '_' || c.is_ascii_alphabetic() || (i > 0 && c.is_ascii_digit()));
        if name.is_empty()
            || !valid
            || matches!(
                name.to_ascii_lowercase().as_str(),
                "x" | "y" | "z" | "pi" | "e"
            )
            || FUNCTIONS.contains(&name.to_ascii_lowercase().as_str())
        {
            return Err(format!("Invalid parameter name: {name}"));
        }
        params.insert(
            name.to_owned(),
            value
                .trim()
                .parse::<f64>()
                .map_err(|_| format!("Invalid value for {name}"))?,
        );
    }
    let expression = normalize(text, &params)?;
    let mut parser = Parser {
        tokens: &expression,
        cursor: 0,
        params: &params,
        program: Vec::new(),
    };
    parser.expression(0, 0)?;
    if parser.cursor != expression.len() {
        return Err("Unexpected trailing equation token".into());
    }
    Ok((0..axes[0].len())
        .into_par_iter()
        .map_init(
            || vec![0.0; parser.program.len()],
            |registers, i| {
                for (index, instruction) in parser.program.iter().enumerate() {
                    registers[index] = match *instruction {
                        Op::Constant(v) => v,
                        Op::Axis(a) => axes[a][i] as f64,
                        Op::Unary(f, a) => f(registers[a]),
                        Op::Binary(f, a, b) => f(registers[a], registers[b]),
                        Op::Where(c, a, b) => {
                            if registers[c] != 0.0 {
                                registers[a]
                            } else {
                                registers[b]
                            }
                        }
                    };
                }
                registers[registers.len() - 1] as f32
            },
        )
        .collect())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn supports_parameters_comparisons_and_implicit_multiplication() {
        let axes: [&[f32]; 3] = [&[-1.0, 2.0], &[0.0, 0.0], &[0.0, 0.0]];
        let values = evaluate(
            "F(X,Y,Z) = where(x<0, log(e)+k, 2X**2+sin[pi])",
            "k=3",
            axes,
        )
        .unwrap();
        assert_eq!(values, vec![4.0, 8.0]);
        assert_eq!(evaluate("-X**2", "", axes).unwrap(), vec![-1.0, -4.0]);
        assert_eq!(evaluate("X%2", "", axes).unwrap(), vec![1.0, 0.0]);
        assert!(evaluate("print(x)", "", axes).is_err());
        assert!(evaluate("missing+x", "", axes).is_err());
    }
}
