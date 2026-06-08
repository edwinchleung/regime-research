import { Routes, Route, NavLink, Navigate, useLocation } from "react-router-dom";
import { lazy, Suspense } from "react";
import { AnimatePresence } from "framer-motion";
import { PageTransition } from "./components/PageTransition";

const SimulationPage = lazy(() => import("./pages/SimulationPage"));
const PortfolioPage = lazy(() => import("./pages/PortfolioPage"));
const RegimePage = lazy(() => import("./pages/RegimePage"));
const PositionsPage = lazy(() => import("./pages/PositionsPage"));
const TradesPage = lazy(() => import("./pages/TradesPage"));
const LiveSimulationPage = lazy(() => import("./pages/LiveSimulationPage"));

const navItems = [
  { to: "/simulation", label: "Simulation" },
  { to: "/live", label: "Live" },
  { to: "/portfolio", label: "Portfolio" },
  { to: "/regime", label: "Regime" },
  { to: "/positions", label: "Positions" },
  { to: "/trades", label: "Trades" },
];

export default function App() {
  const location = useLocation();

  return (
    <div className="min-h-screen bg-[var(--bg-1)]">
      <nav className="sticky top-0 z-50 bg-[var(--bg-2)] border-b border-[var(--border-subtle)] px-6 py-0 flex items-center gap-6 h-16">
        <span className="font-bold text-[var(--text-primary)] text-lg mr-2">
          HMM Regime
        </span>
        {navItems.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            className={({ isActive }) =>
              `text-sm px-4 py-2 rounded-md transition-all duration-150 relative ${
                isActive
                  ? "text-[var(--text-primary)] bg-[var(--bg-3)]"
                  : "text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-3)]"
              }`
            }
          >
            {({ isActive }) => (
              <>
                {item.label}
                {isActive && (
                  <span className="absolute bottom-0 left-0 right-0 h-0.5 bg-[var(--color-accent)]" />
                )}
              </>
            )}
          </NavLink>
        ))}
      </nav>
      <main className="max-w-[1400px] mx-auto p-6 md:p-8">
        <AnimatePresence mode="wait">
          <Suspense
            key={location.pathname}
            fallback={
              <div className="text-[var(--text-secondary)] text-sm">
                Loading...
              </div>
            }
          >
            <PageTransition>
              <Routes location={location} key={location.pathname}>
                <Route path="/simulation" element={<SimulationPage />} />
                <Route path="/live" element={<LiveSimulationPage />} />
                <Route path="/portfolio" element={<PortfolioPage />} />
                <Route path="/regime" element={<RegimePage />} />
                <Route path="/positions" element={<PositionsPage />} />
                <Route path="/trades" element={<TradesPage />} />
                <Route path="*" element={<Navigate to="/simulation" replace />} />
              </Routes>
            </PageTransition>
          </Suspense>
        </AnimatePresence>
      </main>
    </div>
  );
}
