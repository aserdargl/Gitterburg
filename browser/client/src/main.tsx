import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { GitterburgWebApp } from "./presentation/GitterburgWebApp";
import "./styles.css";

const root = document.getElementById("root");
if (!root) throw new Error("Gitterburg web root is unavailable.");

createRoot(root).render(<StrictMode><GitterburgWebApp /></StrictMode>);

