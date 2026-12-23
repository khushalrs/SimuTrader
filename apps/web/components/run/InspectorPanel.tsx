"use client"

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { formatCurrency } from "@/lib/utils"
import { useEffect, useState } from "react"
import useSWR from "swr"
import { RunPositionOut, getRunTopHoldings, RunFillOut } from "@/lib/api"

export function useDebounce<T>(value: T, delay: number): T {
    const [debouncedValue, setDebouncedValue] = useState<T>(value);
    useEffect(() => {
        const handler = setTimeout(() => {
            setDebouncedValue(value);
        }, delay);
        return () => {
            clearTimeout(handler);
        };
    }, [value, delay]);
    return debouncedValue;
}

interface InspectorPanelProps {
    runId: string;
    status?: string;
    date?: string;
    equity?: number;
    baseCurrency?: string;
    selectedFill?: RunFillOut | null;
    onClearSelectedFill?: () => void;
}

export function InspectorPanel({
    runId,
    status,
    date,
    equity,
    baseCurrency = "USD",
    selectedFill,
    onClearSelectedFill
}: InspectorPanelProps) {
    const debouncedDate = useDebounce(date, 200);

    const { data: topHoldings, isLoading } = useSWR(
        status === "SUCCEEDED" ? `/runs/${runId}/top-holdings?limit=5` : null,
        () => getRunTopHoldings(runId, 5),
        { revalidateOnFocus: false }
    );
    const holdings = topHoldings || [];

    return (
        <Card className="col-span-1 h-full border-l-4 border-l-primary/20 flex flex-col justify-between">
            <div>
                <CardHeader className="pb-3 flex flex-row items-center justify-between space-y-0">
                    <CardTitle className="text-sm uppercase tracking-wide text-muted-foreground">Inspector</CardTitle>
                </CardHeader>

                <CardContent className="pt-2">
                    {selectedFill ? (
                        <div className="space-y-3">
                            <dl className="space-y-2 text-sm">
                                {[
                                    ["Trade", `${selectedFill.side} ${selectedFill.symbol}`],
                                    ["Date", String(selectedFill.date).substring(0, 10)],
                                    ["Quantity", Number(selectedFill.qty).toLocaleString("en-US", { maximumFractionDigits: 4 })],
                                    ["Price", Number(selectedFill.price).toFixed(2)],
                                    ["Commission", Number(selectedFill.commission ?? 0).toFixed(2)],
                                ].map(([label, value]) => (
                                    <div key={label} className="flex justify-between">
                                        <dt className="text-muted-foreground">{label}</dt>
                                        <dd className="font-mono">{value}</dd>
                                    </div>
                                ))}
                            </dl>
                            {onClearSelectedFill && (
                                <Button
                                    variant="ghost"
                                    size="sm"
                                    className="w-full text-xs text-muted-foreground hover:text-foreground h-7"
                                    onClick={onClearSelectedFill}
                                >
                                    Clear Selected Fill
                                </Button>
                            )}
                        </div>
                    ) : (
                        <div className="space-y-6">
                            <div className="space-y-1">
                                <span className="text-xs text-muted-foreground">Date</span>
                                <div className="font-mono text-lg font-medium">{date || "N/A"}</div>
                            </div>

                            <div className="space-y-1">
                                <span className="text-xs text-muted-foreground">Equity</span>
                                <div className="text-2xl font-bold">
                                    {equity !== undefined ? formatCurrency(equity, baseCurrency) : "N/A"}
                                </div>
                            </div>

                            {(!isLoading && holdings.length > 0) && (
                                <div className="space-y-2 pt-4 border-t">
                                    <span className="text-xs text-muted-foreground block font-semibold uppercase">Top Holdings</span>
                                    <div className="space-y-2 text-sm">
                                        {holdings.map(pos => (
                                            <div key={pos.symbol} className="flex justify-between items-center">
                                                <span className="font-medium">{pos.symbol}</span>
                                                <span className="text-muted-foreground font-mono">
                                                    {pos.weight !== undefined && pos.weight !== null
                                                        ? `${(pos.weight * 100).toFixed(1)}%`
                                                        : formatCurrency(pos.market_value_base, baseCurrency)}
                                                </span>
                                            </div>
                                        ))}
                                    </div>
                                </div>
                            )}
                        </div>
                    )}
                </CardContent>
            </div>
        </Card>
    )
}
