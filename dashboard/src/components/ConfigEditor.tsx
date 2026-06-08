import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";

interface SectionProps {
  title: string;
  fields: Record<string, unknown>;
  onChange: (key: string, value: unknown) => void;
}

function ConfigSection({ title, fields, onChange }: SectionProps) {
  const [open, setOpen] = useState(false);
  return (
    <Collapsible open={open} onOpenChange={setOpen} className="border border-[hsl(var(--border))] rounded-lg p-3 mb-2">
      <CollapsibleTrigger className="flex w-full justify-between items-center text-sm font-medium">
        {title}
        <span className="text-xs text-[hsl(var(--muted-foreground))]">{open ? "▼" : "▶"}</span>
      </CollapsibleTrigger>
      <CollapsibleContent className="mt-3 space-y-2">
        {Object.entries(fields).map(([key, value]) => (
          <div key={key} className="flex items-center gap-3">
            <label className="text-xs text-[hsl(var(--muted-foreground))] w-40">{key}</label>
            <Input
              className="h-8 text-sm bg-[hsl(var(--muted))] border-none"
              value={Array.isArray(value) ? (value as string[]).join(", ") : String(value)}
              onChange={(e) => {
                const raw = e.target.value;
                if (typeof value === "number") onChange(key, Number(raw));
                else if (Array.isArray(value)) onChange(key, raw.split(",").map((s: string) => s.trim()));
                else onChange(key, raw);
              }}
            />
          </div>
        ))}
      </CollapsibleContent>
    </Collapsible>
  );
}

export default function ConfigEditor() {
  const queryClient = useQueryClient();
  const { data: config } = useQuery({ queryKey: ["config"], queryFn: api.getConfig });
  const [local, setLocal] = useState<Record<string, Record<string, unknown>>>({});

  const effectiveLocal = Object.keys(local).length > 0
    ? local
    : ((config as Record<string, Record<string, unknown>> | undefined) ?? {});

  const mutation = useMutation({
    mutationFn: (data: Record<string, unknown>) => api.updateConfig(data),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["config"] }),
  });

  const handleChange = (section: string) => (key: string, value: unknown) => {
    setLocal((prev) => ({
      ...prev,
      [section]: { ...prev[section], [key]: value },
    }));
  };

  const handleSave = () => mutation.mutate(effectiveLocal);

  const sections = [
    { key: "hmm", title: "HMM" },
    { key: "walk_forward", title: "Walk Forward" },
    { key: "evaluation", title: "Evaluation" },
  ];

  return (
    <div className="space-y-2">
      {sections.map((s) => (
        <ConfigSection
          key={s.key}
          title={s.title}
          fields={(effectiveLocal[s.key] as Record<string, unknown>) || {}}
          onChange={handleChange(s.key)}
        />
      ))}
      <Button size="sm" onClick={handleSave} disabled={mutation.isPending}>
        {mutation.isPending ? "Saving..." : "Save Config"}
      </Button>
    </div>
  );
}
