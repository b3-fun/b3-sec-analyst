import { Search, ChartColumn, FileText } from "lucide-react"

export const guide = {
  repo: "b3-sec-analyst",
  title: "SEC Analyst",
  summary: "Trace a company’s financial results back to its filings.",
  action: "Open SEC Analyst",
  steps: [
    { icon: Search, title: "Choose a company", text: "Open the NVDA sample or look up a ticker for a fresh report." },
    { icon: ChartColumn, title: "Explore a year", text: "Select a point on the chart to see the figures behind that year’s margin." },
    { icon: FileText, title: "Verify the numbers", text: "Inspect the calculation and open the original SEC filing when available." },
  ],
}
