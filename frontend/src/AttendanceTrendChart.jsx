import { format } from 'date-fns'
import {
  Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'

export default function AttendanceTrendChart({ data, height = 260, fillId = 'attendanceFill' }) {
  return (
    <div className="chart-wrap">
      <ResponsiveContainer width="100%" height={height}>
        <AreaChart data={data} margin={{ top: 10, right: 6, left: -20, bottom: 0 }}>
          <defs>
            <linearGradient id={fillId} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#a3e635" stopOpacity={0.28} />
              <stop offset="100%" stopColor="#a3e635" stopOpacity={0.01} />
            </linearGradient>
          </defs>
          <CartesianGrid stroke="#2d322c" strokeDasharray="3 5" vertical={false} />
          <XAxis
            dataKey="date"
            tickFormatter={(value) => format(new Date(`${value}T00:00:00`), 'd')}
            stroke="#747b70"
            tickLine={false}
            axisLine={false}
          />
          <YAxis allowDecimals={false} stroke="#747b70" tickLine={false} axisLine={false} />
          <Tooltip
            contentStyle={{ background: '#1b1e1b', border: '1px solid #343a32', borderRadius: 10, color: '#f4f4f5' }}
            labelFormatter={(value) => format(new Date(`${value}T00:00:00`), 'MMM d')}
          />
          <Area type="monotone" dataKey="present" name="Present" stroke="#a3e635" fill={`url(#${fillId})`} strokeWidth={2} />
          <Area type="monotone" dataKey="late" name="Late" stroke="#f59e0b" fill="transparent" strokeWidth={1.5} />
          <Area type="monotone" dataKey="absent" name="Absent" stroke="#ef4444" fill="transparent" strokeWidth={1.5} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  )
}
