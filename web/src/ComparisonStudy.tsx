import { useEffect, useState, type ReactNode } from "react";
import type { Crop } from "./harvestData";
import { api } from "./worldData";
import "./wineFusion.css";

export function ComparisonStudy<T>({
  token,
  scope,
  crop = "wine",
  children,
  className = "",
}: {
  token: string;
  scope: "wine-fusion" | "wine-network" | "crop-comparison";
  crop?: Crop;
  children: (report: T) => ReactNode;
  className?: string;
}) {
  const [report, store] = useState<T>();
  const [error, warn] = useState("");
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const ctrl = new AbortController();
    store(undefined);
    warn("");
    api<T>(token, crop, ctrl.signal, {}, scope)
      .then((data) => {
        if (!ctrl.signal.aborted) store(data);
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) warn(e.message);
      });
    return () => ctrl.abort();
  }, [scope, token, attempt, crop]);
  return (
    <div className={"csWorkspace wrWorkspace fuWorkspace " + className}>
      {error ? (
        <div className="trLoading" role="alert">
          {error}
          <button onClick={() => retry(attempt + 1)}>Réessayer</button>
        </div>
      ) : report ? (
        children(report)
      ) : (
        <div className="trLoading" role="status">
          Chargement des comparaisons météo et satellite…
        </div>
      )}
    </div>
  );
}
