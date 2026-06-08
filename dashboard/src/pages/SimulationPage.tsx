import { useNavigate } from "react-router-dom";
import { useEffect } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import ConfigEditor from "../components/ConfigEditor";
import ProgressStream from "../components/ProgressStream";
import { useSimulation } from "../hooks/useSimulation";
import { useSimulationStore } from "../store";

export default function SimulationPage() {
  const { run, stop, events, isRunning } = useSimulation();
  const result = useSimulationStore((s) => s.result);
  const navigate = useNavigate();

  // Cleanup WebSocket on unmount
  useEffect(() => {
    return () => stop();
  }, [stop]);

  // Auto-navigate to portfolio on completion
  useEffect(() => {
    if (result && !isRunning) {
      const timer = setTimeout(() => navigate("/portfolio"), 1500);
      return () => clearTimeout(timer);
    }
  }, [result, isRunning, navigate]);

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>Configuration</CardTitle>
        </CardHeader>
        <CardContent>
          <ConfigEditor />
        </CardContent>
      </Card>

      <div className="flex gap-3">
        <Button onClick={run} disabled={isRunning} className="w-full">
          {isRunning ? "Running..." : "Run Simulation"}
        </Button>
      </div>

      {(isRunning || events.length > 0) && (
        <Card>
          <CardHeader>
            <CardTitle>Progress</CardTitle>
          </CardHeader>
          <CardContent>
            <ProgressStream events={events} />
          </CardContent>
        </Card>
      )}
    </div>
  );
}
