import { useMemo } from 'react';
import ReactFlow, { Background, Controls, Handle, Position } from 'reactflow';
import { Check, AlertTriangle, XCircle, Loader2, Circle } from 'lucide-react';
import { Card } from '../ui/Card';
import { Badge } from '../ui/Badge';

export const PIPELINE_STAGES = [
  { id: 'discovery', label: '1. Discovery', subtitle: 'AST & Call Graph' },
  { id: 'extraction', label: '2. Rule Extraction', subtitle: 'Business Logic' },
  { id: 'migration', label: '3. Java Migration', subtitle: 'Java Synthesis' },
  { id: 'review', label: '4. CodeRabbit Review', subtitle: 'Semantic Audit' },
  { id: 'testing', label: '5. Equivalence Test', subtitle: 'Output Parity' },
];

const STATUS_STYLE = {
  pending: {
    border: 'border-[#E2EAF2] bg-white',
    text: 'text-[#64748B]',
    Icon: Circle,
  },
  running: {
    border: 'border-[#4A8AB8] bg-[#83D6E5]/15 ring-2 ring-[#4A8AB8]/30 animate-pulse',
    text: 'text-[#344F91]',
    Icon: Loader2,
  },
  completed: {
    border: 'border-emerald-300 bg-emerald-50/40',
    text: 'text-emerald-700',
    Icon: Check,
  },
  warning: {
    border: 'border-amber-300 bg-amber-50/40',
    text: 'text-amber-700',
    Icon: AlertTriangle,
  },
  failed: {
    border: 'border-rose-300 bg-rose-50/40',
    text: 'text-rose-700',
    Icon: XCircle,
  },
};

function StageNode({ data }) {
  const status = data.status || 'pending';
  const style = STATUS_STYLE[status] || STATUS_STYLE.pending;
  const Icon = style.Icon;

  return (
    <button
      type="button"
      onClick={() => data.onSelect?.(data.id)}
      data-testid={`pipeline-node-${data.id}`}
      data-status={status}
      data-active={data.isActive ? 'true' : 'false'}
      className={`min-w-[175px] rounded-xl border px-3.5 py-2.5 text-left shadow-sm transition-all cursor-pointer focus:outline-none ${
        style.border
      } ${data.isActive ? 'ring-2 ring-[#344F91]/40' : ''}`}
    >
      <Handle type="target" position={Position.Left} className="!bg-[#4A8AB8]" />
      <div className="flex items-center justify-between gap-2">
        <span className="flex items-center gap-1.5 text-xs font-semibold text-[#26364B]">
          <Icon
            className={`h-3.5 w-3.5 ${style.text} ${
              status === 'running' ? 'animate-spin' : ''
            }`}
          />
          {data.label}
        </span>
        <Badge variant={status} className="px-2 py-0 text-[10px] uppercase">
          {status}
        </Badge>
      </div>
      <p className="mt-1 text-[11px] text-[#64748B]">{data.subtitle}</p>
      <Handle type="source" position={Position.Right} className="!bg-[#344F91]" />
    </button>
  );
}

const nodeTypes = { stageNode: StageNode };

export function PipelineFlow({
  stageStatuses = {},
  activeStage = 'discovery',
  onSelectStage = () => {},
}) {
  const nodes = useMemo(
    () =>
      PIPELINE_STAGES.map((stage, idx) => ({
        id: stage.id,
        type: 'stageNode',
        position: { x: idx * 215, y: 28 },
        data: {
          id: stage.id,
          label: stage.label,
          subtitle: stage.subtitle,
          status: stageStatuses[stage.id] || 'pending',
          isActive: activeStage === stage.id,
          onSelect: onSelectStage,
        },
      })),
    [stageStatuses, activeStage, onSelectStage]
  );

  const edges = useMemo(
    () =>
      PIPELINE_STAGES.slice(0, -1).map((stage, idx) => {
        const nextStage = PIPELINE_STAGES[idx + 1];
        const sourceStatus = stageStatuses[stage.id] || 'pending';
        const targetStatus = stageStatuses[nextStage.id] || 'pending';
        const isRunningEdge = targetStatus === 'running' || sourceStatus === 'running';
        const isDoneEdge = sourceStatus === 'completed' || sourceStatus === 'warning';

        return {
          id: `edge-${stage.id}-${nextStage.id}`,
          source: stage.id,
          target: nextStage.id,
          animated: isRunningEdge,
          style: {
            stroke: isRunningEdge ? '#4A8AB8' : isDoneEdge ? '#10B981' : '#CBD5E1',
            strokeWidth: 2,
          },
        };
      }),
    [stageStatuses]
  );

  return (
    <Card
      title="Modernization Pipeline"
      subtitle="Click any stage node to inspect its outputs"
      action={<Badge variant="info">Active: {activeStage}</Badge>}
    >
      <div className="h-[155px] w-full rounded-xl border border-[#E2EAF2] bg-[#F5F8FC]">
        <ReactFlow
          nodes={nodes}
          edges={edges}
          nodeTypes={nodeTypes}
          onNodeClick={(_, node) => onSelectStage(node.id)}
          fitView
          nodesDraggable={false}
          nodesConnectable={false}
          panOnDrag={false}
          zoomOnScroll={false}
        >
          <Background color="#E2EAF2" gap={18} />
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>
    </Card>
  );
}

export default PipelineFlow;
