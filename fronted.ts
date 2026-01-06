import { useEffect, useState } from "react";
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from "recharts";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";

// ---- 假设后端 API ----
// GET /api/yields?start=2025-01-01&end=2026-01-05
// GET /api/news?date=2026-01-05

const TENORS = [
  { key: "3M", label: "3月" },
  { key: "6M", label: "6月" },
  { key: "1Y", label: "1年" },
  { key: "2Y", label: "2年" },
  { key: "3Y", label: "3年" },
  { key: "5Y", label: "5年" },
  { key: "7Y", label: "7年" },
  { key: "10Y", label: "10年" },
  { key: "30Y", label: "30年" },
];

export default function BondYieldApp() {
  const [data, setData] = useState([]);
  const [selectedTenors, setSelectedTenors] = useState(["10Y"]);
  const [start, setStart] = useState("2025-01-01");
  const [end, setEnd] = useState("2026-01-05");
  const [news, setNews] = useState([]);

  useEffect(() => {
    fetch(`/api/yields?start=${start}&end=${end}`)
      .then((r) => r.json())
      .then(setData);
  }, [start, end]);

  const onPointClick = (payload) => {
    const date = payload?.payload?.date;
    if (!date) return;
    fetch(`/api/news?date=${date}`)
      .then((r) => r.json())
      .then(setNews);
  };

  return (
    <div className="p-6 space-y-6">
      <h1 className="text-xl font-semibold">中国国债收益率曲线</h1>

      <Card>
        <CardContent className="flex gap-4 items-center">
          <label>
            开始日期
            <input
              type="date"
              value={start}
              onChange={(e) => setStart(e.target.value)}
            />
          </label>
          <label>
            结束日期
            <input
              type="date"
              value={end}
              onChange={(e) => setEnd(e.target.value)}
            />
          </label>
        </CardContent>
      </Card>

      <Card>
        <CardContent className="flex flex-wrap gap-2">
          {TENORS.map((t) => (
            <Button
              key={t.key}
              variant={selectedTenors.includes(t.key) ? "default" : "outline"}
              onClick={() =>
                setSelectedTenors((prev) =>
                  prev.includes(t.key)
                    ? prev.filter((x) => x !== t.key)
                    : [...prev, t.key]
                )
              }>
              {t.label}
            </Button>
          ))}
        </CardContent>
      </Card>

      <Card className="h-[400px]">
        <CardContent className="h-full">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={data}>
              <XAxis dataKey="date" />
              <YAxis />
              <Tooltip />
              <Legend />
              {selectedTenors.map((t) => (
                <Line
                  key={t}
                  type="monotone"
                  dataKey={t}
                  dot={{ onClick: onPointClick }}
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </CardContent>
      </Card>

      <Card>
        <CardContent>
          <h2 className="font-medium mb-2">当日相关新闻</h2>
          {news.length === 0 && (
            <div className="text-sm">点击曲线某一天查看新闻</div>
          )}
          <ul className="space-y-2">
            {news.map((n) => (
              <li key={n.id} className="text-sm">
                <div className="font-medium">{n.title}</div>
                <div className="text-xs text-muted-foreground">
                  {n.publish_time}
                </div>
              </li>
            ))}
          </ul>
        </CardContent>
      </Card>
    </div>
  );
}
