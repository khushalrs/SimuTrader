"use client"

import useSWR from "swr"
import { ShieldCheck } from "lucide-react"
import { getResearchJobRobustness, ResearchRobustness } from "@/lib/api"
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"

interface RobustnessSummaryCardProps {
    jobId: string
}

const pct = (value?: number | null) =>
    typeof value === "number" ? `${(value * 100).toFixed(1)}%` : null

/** Shows only checks the API computed for this job. A check that did not run says so. */
export function RobustnessSummaryCard({ jobId }: RobustnessSummaryCardProps) {
    const { data } = useSWR<ResearchRobustness | null>(
        `/research/jobs/${jobId}/robustness`,
        () => getResearchJobRobustness(jobId),
        { refreshInterval: (latest) => (latest ? 0 : 3000) }
    )

    const plateau = data?.sensitivity?.plateau_score
    const mc = data?.monte_carlo_tail
    const efficiency = data?.walk_forward_efficiency

    const rows = [
        {
            name: "Parameter stability",
            meaning: "How well settings next to the best one perform (1 = just as well)",
            value: typeof plateau === "number" ? plateau.toFixed(2) : null,
        },
        {
            name: "Walk-forward efficiency",
            meaning: "Out-of-sample return as a share of in-sample return",
            value: typeof efficiency === "number" ? efficiency.toFixed(2) : null,
        },
        {
            name: "Chance of a positive return",
            meaning: mc?.n ? `${mc.n.toLocaleString("en-US")} resampled paths of the best run` : "Resampled paths of the best run",
            value: pct(mc?.probability_positive),
        },
        {
            name: "95% drawdown at risk",
            meaning: "Only 5% of resampled paths fell further than this",
            value: pct(mc?.drawdown_at_risk_95),
        },
    ]

    return (
        <Card className="border border-border/60 shadow-sm overflow-hidden">
            <CardHeader className="pb-3 border-b border-border/30">
                <CardTitle className="text-base font-semibold flex items-center gap-2">
                    <ShieldCheck className="w-5 h-5" /> Robustness checks
                </CardTitle>
                <CardDescription className="text-xs">
                    {data === undefined
                        ? "Loading…"
                        : data === null
                          ? "Not available yet. Results appear when the job finishes."
                          : "Computed from this job's runs."}
                </CardDescription>
            </CardHeader>
            <CardContent className="pt-4">
                <Table>
                    <TableHeader>
                        <TableRow className="bg-muted/30 text-xs">
                            <TableHead className="font-semibold">Check</TableHead>
                            <TableHead className="font-semibold">What it means</TableHead>
                            <TableHead className="text-right font-semibold">Result</TableHead>
                        </TableRow>
                    </TableHeader>
                    <TableBody className="text-xs">
                        {rows.map((row) => (
                            <TableRow key={row.name}>
                                <TableCell className="font-medium">{row.name}</TableCell>
                                <TableCell className="text-muted-foreground">{row.meaning}</TableCell>
                                <TableCell className="text-right font-mono font-bold">
                                    {row.value ?? <span className="font-normal text-muted-foreground">Not run</span>}
                                </TableCell>
                            </TableRow>
                        ))}
                    </TableBody>
                </Table>
            </CardContent>
        </Card>
    )
}
