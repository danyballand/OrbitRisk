import { createRoot } from "react-dom/client";
import { Orbit } from "lucide-react";
import "@fontsource-variable/inter";
import "./phenomena.css";
import "./atlas.css";
import { Observatory } from "./Observatory";
import type { Offline } from "./observatoryData";

const source = document.getElementById("data")!;
const offline: Offline = JSON.parse(source.textContent!);
source.remove();
createRoot(document.getElementById("report")!).render(
  <>
    <header className="offlineHeading">
      <strong>
        <Orbit /> OrbitRisk
      </strong>
      <h1>Observatoire agricole</h1>
      <span>Édition hors ligne</span>
    </header>
    <Observatory token="" offline={offline} />
  </>,
);
