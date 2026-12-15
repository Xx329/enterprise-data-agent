import * as ec from "echarts/core";
import { BarChart } from "echarts/charts";
import { GridComponent, TooltipComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
ec.use([BarChart, GridComponent, TooltipComponent, CanvasRenderer]);
export { ec };
