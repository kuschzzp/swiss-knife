/**
 * 后台图表的按需注册入口：仅引入使用的图表与组件，控制 admin 懒加载分块体积。
 * 前台不导入本文件，echarts 只会进入 admin 异步 chunk。
 */
import * as echarts from 'echarts/core'
import { BarChart, LineChart, PieChart } from 'echarts/charts'
import { GridComponent, TooltipComponent } from 'echarts/components'
import { SVGRenderer } from 'echarts/renderers'

echarts.use([BarChart, LineChart, PieChart, GridComponent, TooltipComponent, SVGRenderer])

export { echarts }
export type AdminEchartsOption = echarts.EChartsCoreOption
