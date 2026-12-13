import { createRoot } from "react-dom/client";
import { App } from "./App";
import "@fontsource-variable/inter";
import "@fontsource-variable/space-grotesk";
import "./styles.css";
import "./studio.css";

createRoot(document.getElementById("root")!).render(<App />);
