from __future__ import annotations


IQ_BLEND_ENVELOPE_SCALE = 4.0
IQ_DEFAULT_BLEND_WIDTH = 0.18
IQ_DEFAULT_SMOOTHING = 0.12
IQ_MIN_SMOOTHING = 1.0e-6
IQ_SMIN_DESCRIPTION = "Contact-local IQ smooth union with an idempotent transition envelope."
IQ_SMIN_EQUATION = (
    "w=smoothstep(t); q=4w(1-w)clamp(|a-b|/k,0,1); "
    "F=(1-q)((1-w)a+wb)+q*smin(a,b,k)."
)
IQ_SMIN_NOTE = (
    "The IQ smooth minimum acts only inside the contact corridor. "
    "The contrast envelope makes F(a,a)=a and preserves both corridor endpoints."
)

