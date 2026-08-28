import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { activeBrand } from "./branding/brandCatalog";
import { GitterburgWebApp } from "./presentation/GitterburgWebApp";
import "./styles.css";

const root = document.getElementById("root");
const brand = activeBrand();
document.title = `${brand.displayName} Web`;
if (!root) throw new Error(`${brand.displayName} web root is unavailable.`);

createRoot(root).render(<StrictMode><GitterburgWebApp /></StrictMode>);
