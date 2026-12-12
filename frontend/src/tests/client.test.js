import { vi } from 'vitest';
import apiClient, { runStage } from '../api/client';
import { normalizeLineRange } from '../hooks/usePipeline';

describe('API client Live FastAPI integration & error resilience', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('posts { repo_path, file_name } to /api/migrate and validates UnifiedResponse', async () => {
    const mockUnifiedResponse = {
      success: true,
      stage: 'migration',
      status: 'completed',
      data: {
        java_code: 'public class LoanCalculator {}',
      },
      errors: [],
      warnings: [],
      traceability: [
        {
          cobol_paragraph: 'CALC-RATE',
          cobol_lines: [20, 28],
          java_method: 'calculateRate',
          java_lines: [14, 23],
          rule_summary: 'Interest tier selection',
        },
      ],
    };

    const postSpy = vi
      .spyOn(apiClient, 'post')
      .mockResolvedValueOnce({ data: mockUnifiedResponse });

    const result = await runStage(
      'migration',
      { repo_path: '../samples', file_name: 'loan_calculator.cbl' },
      false
    );

    expect(postSpy).toHaveBeenCalledWith('/api/migrate', {
      repo_path: '../samples',
      file_name: 'loan_calculator.cbl',
    });
    expect(result.success).toBe(true);
    expect(result.stage).toBe('migration');
    expect(result.status).toBe('completed');
    expect(result.data).toEqual({ java_code: 'public class LoanCalculator {}' });
    expect(Array.isArray(result.traceability)).toBe(true);
  });

  it('resolves gracefully with success: false and populated errors on HTTP 500', async () => {
    const httpError = Object.assign(new Error('Request failed with status code 500'), {
      response: { status: 500, data: { detail: 'Internal Server Error' } },
    });
    vi.spyOn(apiClient, 'post').mockRejectedValueOnce(httpError);

    const result = await runStage(
      'migration',
      { repo_path: '../samples', file_name: 'loan_calculator.cbl' },
      false
    );

    expect(result.success).toBe(false);
    expect(result.stage).toBe('migration');
    expect(result.status).toBe('failed');
    expect(Array.isArray(result.errors)).toBe(true);
    expect(result.errors.length).toBeGreaterThan(0);
    expect(result.errors[0]).toMatch(/HTTP 500/);
  });

  it('falls back to sample data when backend is unreachable (network error)', async () => {
    const networkError = Object.assign(new Error('Network Error'), {
      code: 'ERR_NETWORK',
    });
    vi.spyOn(apiClient, 'post').mockRejectedValueOnce(networkError);

    const result = await runStage(
      'migration',
      { repo_path: '../samples', file_name: 'loan_calculator.cbl' },
      false
    );

    expect(result.success).toBe(true);
    expect(result.stage).toBe('migration');
    expect(result.status).toBe('completed');
    expect(result.data.java_code).toMatch(/class LoanCalculator/);
  });

  it('normalizes both array and string line ranges in usePipeline', () => {
    expect(normalizeLineRange([20, 28])).toEqual([20, 28]);
    expect(normalizeLineRange('20-28')).toEqual([20, 28]);
    expect(normalizeLineRange('14')).toEqual([14, 14]);
  });
});
