import { render, screen } from '@testing-library/react';
import { PipelineFlow } from '../components/pipeline/PipelineFlow';

describe('PipelineFlow', () => {
  it('renders all 5 stage labels and highlights the active running stage', () => {
    render(
      <PipelineFlow
        stageStatuses={{
          discovery: 'completed',
          extraction: 'completed',
          migration: 'running',
          review: 'pending',
          testing: 'pending',
        }}
        activeStage="migration"
      />
    );

    expect(screen.getByText(/Discovery/)).toBeInTheDocument();
    expect(screen.getByText(/Rule Extraction/)).toBeInTheDocument();
    expect(screen.getByText(/Java Migration/)).toBeInTheDocument();
    expect(screen.getByText(/CodeRabbit Review/)).toBeInTheDocument();
    expect(screen.getByText(/Equivalence Test/)).toBeInTheDocument();

    const migrationNode = screen.getByTestId('pipeline-node-migration');
    expect(migrationNode).toHaveAttribute('data-status', 'running');
    expect(migrationNode).toHaveClass('border-[#4A8AB8]');
    expect(migrationNode).toHaveClass('animate-pulse');
  });
});
