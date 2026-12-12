import React, { useRef, useState } from 'react';
import {
  UploadCloud,
  FileCode2,
  Trash2,
  ArrowRight,
  AlertCircle,
  CheckCircle2,
  RefreshCw,
} from 'lucide-react';
import { Button } from '../ui/Button';
import { Badge } from '../ui/Badge';

const ALLOWED_EXTENSIONS = ['.cob', '.cbl', '.cpy'];

const LOAN_CALCULATOR_SAMPLE = `       IDENTIFICATION DIVISION.
       PROGRAM-ID. LOAN-CALCULATOR.

       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-CREDIT-SCORE PIC 9(3).
       01 WS-LOAN-AMOUNT PIC 9(7)V99.
       01 WS-LOAN-YEARS PIC 9(2).
       01 WS-INTEREST-RATE PIC 9V99.
       01 WS-MONTHLY-INTEREST PIC 9(7)V99.
       01 WS-TOTAL-INTEREST PIC 9(9)V99.
       01 WS-SURCHARGE PIC 9(5)V99.
       01 WS-RESULT PIC 9(9)V99.
       01 WS-ACCOUNT-ID PIC X(10).
       01 WS-PACKED-AMOUNT PIC S9(7)V99 COMP-3.

       PROCEDURE DIVISION.
       MAIN-PROCESS.
           ACCEPT WS-CREDIT-SCORE
           ACCEPT WS-LOAN-AMOUNT
           ACCEPT WS-LOAN-YEARS
           PERFORM CALCULATE-INTEREST
           PERFORM CALCULATE-SURCHARGE
           DISPLAY WS-RESULT
           STOP RUN.

       CALCULATE-INTEREST.
           IF WS-CREDIT-SCORE >= 750
               MOVE 4.5 TO WS-INTEREST-RATE
           ELSE
               IF WS-CREDIT-SCORE >= 650
                   MOVE 6.0 TO WS-INTEREST-RATE
               ELSE
                   MOVE 8.5 TO WS-INTEREST-RATE
               END-IF
           END-IF
           COMPUTE WS-MONTHLY-INTEREST ROUNDED =
               WS-LOAN-AMOUNT * WS-INTEREST-RATE / 1200
           COMPUTE WS-TOTAL-INTEREST ROUNDED =
               WS-MONTHLY-INTEREST * WS-LOAN-YEARS * 12
           MOVE WS-TOTAL-INTEREST TO WS-RESULT.

       CALCULATE-SURCHARGE.
           IF WS-LOAN-AMOUNT > 50000
               COMPUTE WS-SURCHARGE = WS-LOAN-AMOUNT * 0.01
               ADD WS-SURCHARGE TO WS-RESULT
           ELSE
               MOVE 0 TO WS-SURCHARGE
           END-IF.`;

const SAMPLE_COBOL_PLACEHOLDER = LOAN_CALCULATOR_SAMPLE;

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
  onStartMigration = () => {},
  isRunning = false,
}) {
  const fileInputRef = useRef(null);
  const [isDragging, setIsDragging] = useState(false);
  const [isReadingFiles, setIsReadingFiles] = useState(false);
  const [validationError, setValidationError] = useState('');

  const readFileText = (file) => {
    if (typeof file.text === 'function') {
      return file.text();
    }
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(typeof reader.result === 'string' ? reader.result : '');
      reader.onerror = () => reject(reader.error || new Error('Failed to read file'));
      reader.readAsText(file);
    });
  };

  const processFileList = async (fileList) => {
    setValidationError('');
    const incoming = Array.from(fileList || []);
    if (incoming.length === 0) return;

    const invalid = incoming.filter((file) => !hasValidExtension(file.name));
    if (invalid.length > 0) {
      setValidationError(
        `Unsupported file type: ${invalid.map((f) => f.name).join(', ')}. Accepted extensions: .cob, .cbl, .cpy.`
      );
      return;
    }

    setIsReadingFiles(true);
    try {
      const parsedFiles = await Promise.all(
        incoming.map(async (file) => {
          const content = await readFileText(file);
          return {
            name: file.name,
            size: file.size,
            content,
            status: 'Uploaded',
          };
        })
      );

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

      if (parsedFiles[0]?.content && !pastedCobolCode.trim()) {
        onPastedCodeChange(parsedFiles[0].content);
      }
    } catch {
      setValidationError('Unable to read the selected COBOL file. Please try again.');
    } finally {
      setIsReadingFiles(false);
    }
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setIsDragging(false);
    processFileList(e.dataTransfer.files);
  };

  const handleRemoveFile = (fileName) => {
    onFilesChange(uploadedFiles.filter((f) => f.name !== fileName));
  };

  const hasValidInput = uploadedFiles.length > 0 || pastedCobolCode.trim().length > 0;

  const handleStartClick = () => {
    if (!hasValidInput) {
      setValidationError(
        'Please upload at least one COBOL file (.cob, .cbl, .cpy) or paste valid COBOL code before starting migration.'
      );
      return;
    }
    setValidationError('');
    onStartMigration();
  };

  return (
    <div className="space-y-6">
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
            Accepted formats: <span className="font-mono font-medium">.cob, .cbl, .cpy</span>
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
            accept=".cob,.cbl,.cpy"
            className="hidden"
            onChange={async (e) => {
              const selected = Array.from(e.target.files || []);
              e.target.value = '';
              await processFileList(selected);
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

      {/* Section B: Paste Your COBOL Code */}
      <section className="rounded-2xl border border-[#DBEAFE] bg-white p-6 shadow-sm shadow-blue-900/5">
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-sm font-semibold text-[#0F172A]">
            Paste Your COBOL Code
          </h2>
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => {
                setValidationError('');
                onPastedCodeChange(LOAN_CALCULATOR_SAMPLE);
                onFilesChange([
                  {
                    name: 'loan_calculator.cbl',
                    size: LOAN_CALCULATOR_SAMPLE.length,
                    content: LOAN_CALCULATOR_SAMPLE,
                    status: 'Sample',
                  },
                ]);
              }}
              className="text-xs font-semibold text-[#2563EB] hover:text-blue-800 cursor-pointer"
            >
              Load Sample (loan_calculator.cbl)
            </button>
            {pastedCobolCode && (
              <button
                type="button"
                onClick={() => onPastedCodeChange('')}
                className="text-xs font-semibold text-[#475569] hover:text-rose-700 cursor-pointer"
              >
                Clear Code
              </button>
            )}
          </div>
        </div>
        <div className="border-2 border-blue-300 focus-within:border-blue-600 bg-slate-50/60 rounded-xl overflow-hidden transition-colors">
          <textarea
            rows={11}
            value={pastedCobolCode}
            onChange={(e) => {
              setValidationError('');
              onPastedCodeChange(e.target.value);
            }}
            placeholder={SAMPLE_COBOL_PLACEHOLDER}
            aria-label="Paste Your COBOL Code"
            className="w-full bg-transparent p-4 font-mono text-xs leading-6 text-[#0F172A] placeholder-slate-400 focus:outline-none"
          />
        </div>
      </section>

      {/* Section C: Start Migration Button */}
      <div className="flex justify-center pt-1">
        <Button
          type="button"
          variant="primary"
          disabled={!hasValidInput || isRunning || isReadingFiles}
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
