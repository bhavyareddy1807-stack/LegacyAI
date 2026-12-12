import React, { useRef, useState } from 'react';
import {
  UploadCloud,
  FileCode2,
  Trash2,
  ArrowRight,
  AlertCircle,
  CheckCircle2,
  RefreshCw,
  GitBranch,
  Loader2,
  Maximize2,
  Minimize2,
  AlignLeft,
  RotateCcw,
} from 'lucide-react';
import { Button } from '../ui/Button';
import { Badge } from '../ui/Badge';
import {
  fetchGithubRepoLegacyFiles,
  fetchGithubRawFile,
  getSampleGithubRepoResult,
} from '../../api/client';

const ALLOWED_EXTENSIONS = ['.cob', '.cbl', '.cpy', '.for', '.f90'];

const SAMPLE_COBOL_PLACEHOLDER = `       IDENTIFICATION DIVISION.
       PROGRAM-ID. PAYROLL-CALC.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-HOURS         PIC 9(3) VALUE 40.
       01 WS-RATE          PIC 9(4)V99 VALUE 55.00.
       01 WS-GROSS-PAY     PIC 9(7)V99 VALUE 0.
       PROCEDURE DIVISION.
       MAIN-LOGIC.
           COMPUTE WS-GROSS-PAY = WS-HOURS * WS-RATE.
           DISPLAY "GROSS=" WS-GROSS-PAY.
           STOP RUN.`;

function formatBytes(bytes) {
  if (!bytes) return '0 B';
  if (bytes < 1024) return `${bytes} B`;
  return `${(bytes / 1024).toFixed(1)} KB`;
}

function hasValidExtension(fileName) {
  const lower = String(fileName || '').toLowerCase();
  return ALLOWED_EXTENSIONS.some((ext) => lower.endsWith(ext));
}

export function UploadWorkspace({
  uploadedFiles = [],
  onFilesChange = () => {},
  pastedCobolCode = '',
  onPastedCodeChange = () => {},
  targetLanguage = 'Java',
  onTargetLanguageChange = () => {},
  onResetWorkspace = () => {},
  onStartMigration = () => {},
  isRunning = false,
}) {
  const fileInputRef = useRef(null);
  const [isDragging, setIsDragging] = useState(false);
  const [validationError, setValidationError] = useState('');
  const [githubUrl, setGithubUrl] = useState('');
  const [isFetchingRepo, setIsFetchingRepo] = useState(false);
  const [repoContext, setRepoContext] = useState(null);
  const [activeRepoPath, setActiveRepoPath] = useState('');
  const [isFullscreenEditor, setIsFullscreenEditor] = useState(false);

  const processFileList = async (fileList) => {
    setValidationError('');
    const incoming = Array.from(fileList || []);
    if (incoming.length === 0) return;

    const invalid = incoming.filter((file) => !hasValidExtension(file.name));
    if (invalid.length > 0) {
      setValidationError(
        `Unsupported file type: ${invalid.map((f) => f.name).join(', ')}. Accepted extensions: .cob, .cbl, .cpy, .for, .f90.`
      );
      return;
    }

    const readPromises = incoming.map(
      (file) =>
        new Promise((resolve) => {
          const reader = new FileReader();
          reader.onload = () =>
            resolve({
              name: file.name,
              size: file.size,
              content: typeof reader.result === 'string' ? reader.result : '',
              status: 'Uploaded',
            });
          reader.onerror = () =>
            resolve({
              name: file.name,
              size: file.size,
              content: '',
              status: 'Uploaded',
            });
          reader.readAsText(file);
        })
    );

    const parsedFiles = await Promise.all(readPromises);
    const merged = [...uploadedFiles];
    for (const nextFile of parsedFiles) {
      const existingIdx = merged.findIndex((f) => f.name === nextFile.name);
      if (existingIdx >= 0) {
        merged[existingIdx] = nextFile;
      } else {
        merged.push(nextFile);
      }
    }
    onFilesChange(merged);
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setIsDragging(false);
    processFileList(e.dataTransfer.files);
  };

  const handleRemoveFile = (fileName) => {
    onFilesChange(uploadedFiles.filter((f) => f.name !== fileName));
  };

  const applyFetchedRepoFile = (fileObj, branchLabel) => {
    const content = fileObj.content || '';
    onFilesChange([
      {
        name: fileObj.name,
        size: content.length,
        content,
        status: `GitHub (${branchLabel})`,
      },
    ]);
    onPastedCodeChange(content);
    setActiveRepoPath(fileObj.path);
  };

  const handleFetchGithubRepo = async (overrideUrl) => {
    const targetUrl = typeof overrideUrl === 'string' ? overrideUrl : githubUrl;
    setValidationError('');
    setIsFetchingRepo(true);
    try {
      const result = await fetchGithubRepoLegacyFiles(targetUrl);
      setRepoContext(result);
      applyFetchedRepoFile(result.activeFile, result.branch);
    } catch (err) {
      setValidationError(err?.message || 'Unable to fetch GitHub repository.');
    } finally {
      setIsFetchingRepo(false);
    }
  };

  const handleSelectRepoFile = async (fileItem) => {
    if (!repoContext) return;
    setValidationError('');
    if (typeof fileItem.content === 'string') {
      applyFetchedRepoFile(fileItem, repoContext.branch);
      return;
    }
    setIsFetchingRepo(true);
    try {
      const content = await fetchGithubRawFile(
        repoContext.owner,
        repoContext.repo,
        repoContext.branch,
        fileItem.path
      );
      const updatedFile = { ...fileItem, content };
      setRepoContext((prev) => ({
        ...prev,
        files: prev.files.map((f) => (f.path === fileItem.path ? updatedFile : f)),
      }));
      applyFetchedRepoFile(updatedFile, repoContext.branch);
    } catch {
      setValidationError(`Could not load ${fileItem.path} from GitHub.`);
    } finally {
      setIsFetchingRepo(false);
    }
  };

  const handleTrySampleRepo = () => {
    const sampleUrl = 'https://github.com/legacy-ai/cobol-loan-samples';
    setGithubUrl(sampleUrl);
    setValidationError('');
    const result = getSampleGithubRepoResult();
    setRepoContext(result);
    applyFetchedRepoFile(result.activeFile, result.branch);
  };

  const hasValidInput = uploadedFiles.length > 0 || pastedCobolCode.trim().length > 0;

  const handleStartClick = () => {
    if (!hasValidInput) {
      setValidationError(
        'Please upload at least one source file (.cob, .cbl, .cpy, .for, .f90) or paste valid code before starting migration.'
      );
      return;
    }
    setValidationError('');
    onStartMigration();
  };

  const handleFormatCobol = () => {
    if (!pastedCobolCode.trim()) return;
    const formatted = pastedCobolCode
      .split('\n')
      .map((line) => {
        const trimmed = line.trim();
        if (!trimmed) return '';
        if (trimmed.startsWith('*')) return `      ${trimmed}`;
        if (/^(IDENTIFICATION|ENVIRONMENT|DATA|PROCEDURE|WORKING-STORAGE|PROGRAM-ID)/i.test(trimmed)) {
          return `       ${trimmed}`;
        }
        if (/^[A-Z0-9-]+\.$/.test(trimmed)) {
          return `       ${trimmed}`;
        }
        return `           ${trimmed}`;
      })
      .join('\n');
    onPastedCodeChange(formatted);
  };

  return (
    <div className="space-y-8 max-w-5xl mx-auto">
      {/* Page Hero */}
      <div className="text-center max-w-3xl mx-auto pt-1">
        <h1 className="text-3xl font-bold tracking-tight text-[#0F172A]">
          Start Your Code Modernization
        </h1>
        <p className="mt-2 text-base font-semibold text-[#2563EB]">
          Turning Legacy Complexity into Modern Simplicity.
        </p>
        <p className="mt-1.5 text-sm text-[#475569]">
          Upload your existing COBOL files or paste your source code to begin the migration process.
        </p>
      </div>

      {validationError && (
        <div
          role="alert"
          className="flex items-center gap-2.5 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-700"
        >
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{validationError}</span>
        </div>
      )}

      {/* Section A: Upload COBOL Files */}
      <section className="rounded-2xl border border-[#DBEAFE] bg-white p-6 shadow-sm shadow-blue-900/5">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-sm font-semibold text-[#0F172A]">
            Upload COBOL Files
          </h2>
          <span className="text-xs text-[#475569]">
            Accepted formats: <span className="font-mono font-medium">.cob, .cbl, .cpy, .for, .f90</span>
          </span>
        </div>

        <div
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={handleDrop}
          className={`border-2 border-dashed rounded-xl p-8 text-center transition-colors ${
            isDragging
              ? 'border-blue-600 bg-blue-50/80'
              : 'border-blue-400 bg-blue-50/40 hover:border-blue-600 hover:bg-blue-50/70'
          }`}
        >
          <div className="mx-auto w-12 h-12 rounded-full bg-blue-100 text-[#2563EB] flex items-center justify-center mb-3">
            <UploadCloud className="w-6 h-6" />
          </div>
          <p className="text-sm font-semibold text-[#0F172A]">
            Drag and drop your COBOL files here
          </p>
          <p className="my-2 text-xs text-[#475569]">or</p>
          <input
            ref={fileInputRef}
            type="file"
            multiple
            accept=".cob,.cbl,.cpy,.for,.f90"
            className="hidden"
            onChange={(e) => {
              processFileList(e.target.files);
              e.target.value = '';
            }}
          />
          <Button
            type="button"
            variant="primary"
            onClick={() => fileInputRef.current?.click()}
          >
            Browse Files
          </Button>
        </div>

        {uploadedFiles.length > 0 && (
          <ul className="mt-4 space-y-2">
            {uploadedFiles.map((file) => (
              <li
                key={file.name}
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#DBEAFE] bg-[#F0F6FF]/60 px-4 py-2.5"
              >
                <div className="flex items-center gap-3">
                  <FileCode2 className="w-4 h-4 text-[#2563EB]" />
                  <div>
                    <p className="text-xs font-semibold text-[#0F172A] font-mono">
                      {file.name}
                    </p>
                    <p className="text-[11px] text-[#475569]">
                      {formatBytes(file.size)}
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <Badge variant="success">
                    <CheckCircle2 className="w-3 h-3" />
                    {file.status || 'Uploaded'}
                  </Badge>
                  <button
                    type="button"
                    onClick={() => fileInputRef.current?.click()}
                    className="inline-flex items-center gap-1 rounded-lg border border-[#DBEAFE] bg-white px-2.5 py-1 text-xs font-medium text-[#475569] hover:text-[#0F172A] cursor-pointer"
                  >
                    <RefreshCw className="w-3 h-3" />
                    Replace
                  </button>
                  <button
                    type="button"
                    onClick={() => handleRemoveFile(file.name)}
                    className="inline-flex items-center gap-1 rounded-lg border border-rose-200 bg-rose-50 px-2.5 py-1 text-xs font-medium text-rose-700 hover:bg-rose-100 cursor-pointer"
                  >
                    <Trash2 className="w-3 h-3" />
                    Remove
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* Separator */}
      <div className="relative flex items-center justify-center">
        <div className="border-t border-[#DBEAFE] w-full" />
        <span className="bg-[#F0F6FF] px-4 text-xs font-bold tracking-widest text-[#475569]">
          OR
        </span>
        <div className="border-t border-[#DBEAFE] w-full" />
      </div>

      {/* Import from GitHub Repository */}
      <section className="rounded-2xl border border-[#DBEAFE] bg-white p-6 shadow-sm shadow-blue-900/5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <GitBranch className="w-4 h-4 text-[#2563EB]" />
            <h2 className="text-sm font-semibold text-[#0F172A]">
              Import from GitHub Repository
            </h2>
          </div>

          <button
            type="button"
            onClick={handleTrySampleRepo}
            disabled={isFetchingRepo}
            className="rounded-full border border-[#DBEAFE] bg-[#F0F6FF] hover:bg-blue-100 px-3 py-1 text-xs font-semibold text-[#2563EB] transition-colors cursor-pointer"
          >
            Try Sample GitHub Repo
          </button>
        </div>

        <div className="flex flex-col sm:flex-row gap-2.5">
          <input
            type="url"
            value={githubUrl}
            onChange={(e) => {
              setValidationError('');
              setGithubUrl(e.target.value);
            }}
            placeholder="https://github.com/owner/repo"
            aria-label="GitHub Repository URL"
            className="flex-1 rounded-xl border border-[#DBEAFE] bg-[#F0F6FF]/50 px-3.5 py-2.5 text-xs font-mono text-[#0F172A] placeholder-slate-400 focus:border-[#2563EB] focus:bg-white focus:outline-none"
          />
          <Button
            type="button"
            variant="primary"
            disabled={isFetchingRepo || !githubUrl.trim()}
            onClick={() => handleFetchGithubRepo()}
          >
            {isFetchingRepo ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                Fetching...
              </>
            ) : (
              <span>Fetch &amp; Load Repo</span>
            )}
          </Button>
        </div>

        {repoContext && repoContext.files?.length > 0 && (
          <div className="rounded-xl border border-[#DBEAFE] bg-[#F0F6FF]/60 p-3.5 space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="font-semibold text-[#0F172A]">
                Detected Legacy Files in {repoContext.owner}/{repoContext.repo} ({repoContext.branch})
              </span>
              <Badge variant="success">
                {repoContext.files.length} file{repoContext.files.length === 1 ? '' : 's'} found
              </Badge>
            </div>
            <div className="flex flex-wrap gap-2">
              {repoContext.files.map((fileItem) => {
                const isSelected = activeRepoPath === fileItem.path;
                const handleFormatCobol = () => {
    if (!pastedCobolCode.trim()) return;
    const formatted = pastedCobolCode
      .split('\n')
      .map((line) => {
        const trimmed = line.trim();
        if (!trimmed) return '';
        if (trimmed.startsWith('*')) return `      ${trimmed}`;
        if (/^(IDENTIFICATION|ENVIRONMENT|DATA|PROCEDURE|WORKING-STORAGE|PROGRAM-ID)/i.test(trimmed)) {
          return `       ${trimmed}`;
        }
        if (/^[A-Z0-9-]+\.$/.test(trimmed)) {
          return `       ${trimmed}`;
        }
        return `           ${trimmed}`;
      })
      .join('\n');
    onPastedCodeChange(formatted);
  };

  return (
                  <button
                    key={fileItem.path}
                    type="button"
                    onClick={() => handleSelectRepoFile(fileItem)}
                    className={`rounded-lg border px-2.5 py-1 font-mono text-[11px] transition-colors cursor-pointer ${
                      isSelected
                        ? 'border-[#2563EB] bg-blue-600 text-white font-semibold'
                        : 'border-[#DBEAFE] bg-white text-[#0F172A] hover:border-[#2563EB]'
                    }`}
                  >
                    {fileItem.path}
                  </button>
                );
              })}
            </div>
          </div>
        )}
      </section>

      {/* Section B: Paste Your COBOL Code */}
      <section
        className={`rounded-2xl border border-[#DBEAFE] bg-white p-6 shadow-sm shadow-blue-900/5 ${
          isFullscreenEditor ? 'fixed inset-4 z-50 flex flex-col' : ''
        }`}
      >
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <h2 className="text-sm font-semibold text-[#0F172A]">
            Paste Your COBOL Code
          </h2>
          <div className="flex items-center gap-2">
            {pastedCobolCode && (
              <>
                <button
                  type="button"
                  onClick={handleFormatCobol}
                  className="inline-flex items-center gap-1 rounded-lg border border-[#DBEAFE] bg-[#F0F6FF] px-2.5 py-1 text-xs font-semibold text-[#2563EB] hover:bg-blue-100 cursor-pointer"
                >
                  <AlignLeft className="w-3.5 h-3.5" />
                  Format
                </button>
                <button
                  type="button"
                  onClick={() => onPastedCodeChange('')}
                  className="rounded-lg border border-[#DBEAFE] bg-white px-2.5 py-1 text-xs font-semibold text-[#475569] hover:text-rose-700 cursor-pointer"
                >
                  Clear
                </button>
              </>
            )}
            <button
              type="button"
              onClick={() => setIsFullscreenEditor((prev) => !prev)}
              aria-label={isFullscreenEditor ? 'Exit Fullscreen' : 'Fullscreen Editor'}
              className="inline-flex items-center gap-1 rounded-lg border border-[#DBEAFE] bg-white px-2.5 py-1 text-xs font-semibold text-[#475569] hover:text-[#0F172A] cursor-pointer"
            >
              {isFullscreenEditor ? (
                <>
                  <Minimize2 className="w-3.5 h-3.5" />
                  Exit Fullscreen
                </>
              ) : (
                <>
                  <Maximize2 className="w-3.5 h-3.5" />
                  Full Screen
                </>
              )}
            </button>
          </div>
        </div>
        <div
          className={`border-2 border-blue-300 focus-within:border-blue-600 bg-slate-50/60 rounded-xl overflow-hidden transition-colors flex ${
            isFullscreenEditor ? 'flex-1' : ''
          }`}
        >
          <div
            aria-hidden="true"
            className="select-none border-r border-[#DBEAFE] bg-[#F0F6FF]/80 px-2.5 py-4 text-right font-mono text-xs leading-6 text-[#64748B] min-w-[2.75rem]"
          >
            {Array.from(
              { length: Math.max(11, (pastedCobolCode || SAMPLE_COBOL_PLACEHOLDER).split('\n').length) },
              (_, idx) => (
                <div key={idx}>{idx + 1}</div>
              )
            )}
          </div>
          <textarea
            rows={isFullscreenEditor ? 24 : 11}
            value={pastedCobolCode}
            onChange={(e) => {
              setValidationError('');
              onPastedCodeChange(e.target.value);
            }}
            placeholder={SAMPLE_COBOL_PLACEHOLDER}
            aria-label="Paste Your COBOL Code"
            className="w-full bg-transparent p-4 font-mono text-xs leading-6 text-[#0F172A] placeholder-slate-400 focus:outline-none resize-y"
          />
        </div>
      </section>

      {/* Section C: Target Language, Reset & Start Migration Actions */}
      <div className="flex flex-wrap items-center justify-center gap-4 pt-1">
        <label className="inline-flex items-center gap-2 rounded-xl border border-[#DBEAFE] bg-white px-3.5 py-2.5 text-xs font-medium text-[#475569] shadow-sm">
          <span>Target Language</span>
          <select
            aria-label="Target Language"
            value={targetLanguage}
            onChange={(e) => onTargetLanguageChange(e.target.value)}
            className="bg-transparent font-semibold text-[#0F172A] focus:outline-none"
          >
            <option value="Java">Java</option>
            <option value="Go">Go</option>
          </select>
        </label>

        <Button
          type="button"
          variant="secondary"
          disabled={isRunning}
          onClick={() => {
            setValidationError('');
            setRepoContext(null);
            setGithubUrl('');
            onResetWorkspace();
          }}
          className="py-3 text-sm rounded-xl"
        >
          <RotateCcw className="w-4 h-4" />
          <span>Reset Workspace</span>
        </Button>

        <Button
          type="button"
          variant="primary"
          disabled={!hasValidInput || isRunning}
          onClick={handleStartClick}
          className="px-8 py-3 text-base rounded-xl shadow-md"
        >
          <span>Start Migration</span>
          <ArrowRight className="w-4 h-4" />
        </Button>
      </div>
    </div>
  );
}

export default UploadWorkspace;
