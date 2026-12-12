import axios from 'axios';
import { MOCK_RESPONSES } from './mockData';

const DEFAULT_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

export const STAGE_ENDPOINTS = {
  discovery: '/api/discover',
  extraction: '/api/analyze',
  migration: '/api/migrate',
  review: '/api/review',
  testing: '/api/test',
  semgrep: '/api/semgrep',
  repair: '/api/repair',
  parallel: '/api/pipeline/parallel',
  publish: '/api/publish',
};

export const apiClient = axios.create({
  baseURL: DEFAULT_BASE_URL,
  timeout: 60000,
  headers: {
    'Content-Type': 'application/json',
  },
});

const REQUIRED_UNIFIED_KEYS = ['success', 'stage', 'status', 'data', 'traceability'];

/**
 * Validates that a backend payload matches the frozen UnifiedResponse envelope.
 */
export function validateUnifiedResponse(payload, expectedStage) {
  if (!payload || typeof payload !== 'object') {
    throw new Error(`Invalid ${expectedStage} response: expected JSON object`);
  }
  for (const key of REQUIRED_UNIFIED_KEYS) {
    if (!(key in payload)) {
      throw new Error(`Invalid ${expectedStage} response: missing required field "${key}"`);
    }
  }
  if (!Array.isArray(payload.traceability)) {
    throw new Error(`Invalid ${expectedStage} response: "traceability" must be an array`);
  }
  return {
    errors: [],
    warnings: [],
    ...payload,
  };
}

function formatErrorResponse(stage, error) {
  const status = error?.response?.status;
  const detail =
    error?.response?.data?.detail ||
    error?.response?.data?.message ||
    error?.message ||
    'Unknown network or server error';

  let message;
  if (status) {
    message = `HTTP ${status}: ${detail}`;
  } else if (error?.code === 'ECONNABORTED') {
    message = `Request timed out calling ${DEFAULT_BASE_URL} during ${stage}.`;
  } else if (error?.code === 'ERR_NETWORK' || /network error/i.test(String(detail))) {
    message = `Cannot reach FastAPI backend at ${DEFAULT_BASE_URL} (${detail}). Please ensure the backend server is running.`;
  } else {
    message = String(detail);
  }

  return {
    success: false,
    stage,
    status: 'failed',
    data: {},
    errors: [message],
    warnings: [],
    traceability: [],
  };
}

/**
 * Executes a single pipeline stage against the Live FastAPI backend.
 */
export async function runStage(stage, payload = {}, useMock = false) {
  const endpoint = STAGE_ENDPOINTS[stage];
  if (!endpoint) {
    return formatErrorResponse(stage, new Error(`Unknown pipeline stage: ${stage}`));
  }

  if (useMock) {
    await new Promise((resolve) => setTimeout(resolve, 350));
    const mockPayload = MOCK_RESPONSES[stage];
    try {
      return validateUnifiedResponse(mockPayload, stage);
    } catch (err) {
      return formatErrorResponse(stage, err);
    }
  }

  try {
    const requestBody = {
      repo_path: payload.repo_path ?? payload.repoPath ?? '../samples',
      file_name: payload.file_name ?? payload.fileName ?? 'program.cbl',
    };

    if (payload.cobol_code) {
      requestBody.cobol_code = payload.cobol_code;
    }
    if (payload.java_code) {
      requestBody.java_code = payload.java_code;
    }
    if (payload.test_errors) {
      requestBody.test_errors = payload.test_errors;
    }
    if (typeof payload.attempt_count === 'number') {
      requestBody.attempt_count = payload.attempt_count;
    }
    if (Array.isArray(payload.files) && payload.files.length > 0) {
      requestBody.files = payload.files;
    }

    const response = await apiClient.post(endpoint, requestBody);
    return validateUnifiedResponse(response.data, stage);
  } catch (err) {
    return formatErrorResponse(stage, err);
  }
}

export default apiClient;
