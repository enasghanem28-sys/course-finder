import { ArrowLeft, FileText, ImageUp, Loader2, ScanText, Search, X } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { fetchOcrExtract, fetchOcrSearch } from '../api/client';
import type { OcrSearchResponse, RankingModel } from '../types/ir';

interface OcrSearchModalProps {
  open: boolean;
  model: RankingModel;
  onClose: () => void;
  onApplyOcrResult: (payload: {
    imageDataUrl: string;
    extractedText: string;
    confidence: number;
    ocrResponse: OcrSearchResponse;
  }) => void;
}

export function OcrSearchModal({
  open,
  model,
  onClose,
  onApplyOcrResult,
}: OcrSearchModalProps) {
  const [imageDataUrl, setImageDataUrl] = useState<string | null>(null);
  const [fileName, setFileName] = useState<string>('');
  const [extractedText, setExtractedText] = useState<string>('');
  const [confidence, setConfidence] = useState<number>(0);
  const [detectedLanguage, setDetectedLanguage] = useState<string>('');
  const [step, setStep] = useState<'upload' | 'review'>('upload');
  const [extracting, setExtracting] = useState(false);
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!open) {
      setStep('upload');
      setError(null);
      setExtracting(false);
      setSearching(false);
    }
  }, [open]);

  if (!open) return null;

  const handleFile = (file: File) => {
    setError(null);
    if (!['image/png', 'image/jpeg', 'image/webp'].includes(file.type)) {
      setError('Please select a PNG, JPEG, or WEBP image.');
      return;
    }
    if (file.size > 5 * 1024 * 1024) {
      setError('Image size must be 5 MB or smaller.');
      return;
    }
    setFileName(file.name);
    setStep('upload');
    setExtractedText('');
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === 'string') {
        setImageDataUrl(reader.result);
      }
    };
    reader.readAsDataURL(file);
  };

  const handleGenerateSampleImage = (lang: 'en' | 'ar' = 'en') => {
    setError(null);
    setStep('upload');
    setExtractedText('');
    const canvas = document.createElement('canvas');
    canvas.width = 780;
    canvas.height = 230;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.fillStyle = '#FFFFFF';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.strokeStyle = '#CBD5E1';
    ctx.lineWidth = 2;
    ctx.strokeRect(12, 12, canvas.width - 24, canvas.height - 24);
    ctx.fillStyle = '#0F172A';

    if (lang === 'ar') {
      ctx.direction = 'rtl';
      ctx.font = 'bold 30px Arial, Tahoma, sans-serif';
      ctx.fillText('مقدمة في الذكاء الاصطناعي وتعلم الآلة', 740, 74);
      ctx.fillStyle = '#334155';
      ctx.font = '22px Arial, Tahoma, sans-serif';
      ctx.fillText('تحليل البيانات والشبكات العصبية بلغة بايثون', 740, 128);
      ctx.fillText('أساسيات الخوارزميات وهياكل البيانات', 740, 168);
      setFileName('sample_arabic_syllabus.png');
    } else {
      ctx.direction = 'ltr';
      ctx.font = 'bold 28px Arial, sans-serif';
      ctx.fillText('CS Syllabus: Machine Learning & Deep Neural Networks', 32, 68);
      ctx.fillStyle = '#334155';
      ctx.font = '20px Arial, sans-serif';
      ctx.fillText('Topics: Supervised Learning, Gradient Descent, Backpropagation,', 32, 118);
      ctx.fillText('Python, PyTorch Transformers, Algorithms and Data Structures.', 32, 152);
      setFileName('sample_syllabus_note.png');
    }
    setImageDataUrl(canvas.toDataURL('image/png'));
  };

  const handleExtractText = async () => {
    if (!imageDataUrl) return;
    setExtracting(true);
    setError(null);
    try {
      const res = await fetchOcrExtract(imageDataUrl);
      if (!res.extracted_text) {
        setError('No readable text could be detected in this image. Try a clearer, high-contrast image.');
        setExtracting(false);
        return;
      }
      const hasArabic = /[\u0600-\u06FF]/.test(res.extracted_text);
      const hasLatin = /[A-Za-z]/.test(res.extracted_text);
      setExtractedText(res.extracted_text);
      setConfidence(res.confidence);
      setDetectedLanguage(
        hasArabic && hasLatin ? 'Arabic + English' : hasArabic ? 'Arabic' : hasLatin ? 'English' : res.languages || 'Unknown'
      );
      setStep('review');
      setExtracting(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'OCR text extraction failed');
      setExtracting(false);
    }
  };

  const handleSearchEditedText = async () => {
    if (!imageDataUrl || !extractedText.trim()) return;
    setSearching(true);
    setError(null);
    try {
      const res = await fetchOcrSearch({
        imageDataUrl,
        editedQuery: extractedText.trim(),
        model,
        expand: true,
        fusion: 'rrf',
      });
      onApplyOcrResult({
        imageDataUrl,
        extractedText: extractedText.trim(),
        confidence: res.confidence || confidence,
        ocrResponse: res,
      });
      setSearching(false);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'OCR search failed');
      setSearching(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 px-4 py-6 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-labelledby="ocr-modal-title"
    >
      <div className="w-full max-w-xl rounded-2xl border border-slate-200 bg-white p-6 shadow-xl space-y-5">
        <div className="flex items-start justify-between gap-4">
          <div className="space-y-1">
            <h2 id="ocr-modal-title" className="text-lg font-bold text-slate-900 flex items-center gap-2">
              <ScanText className="h-5 w-5 text-blue-700" aria-hidden="true" />
              <span>Search Courses by Image (English &amp; Arabic OCR)</span>
            </h2>
            <p className="text-xs text-slate-600">
              {step === 'upload'
                ? 'Upload a course syllabus photo, slide, or notes screenshot. Tesseract OCR extracts English or Arabic text for review before searching.'
                : 'Review or edit the extracted text below, then submit it to the IR search engine.'}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close image search dialog"
            className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900 cursor-pointer"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {step === 'upload' ? (
          <div
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              const file = e.dataTransfer.files?.[0];
              if (file) handleFile(file);
            }}
            className="rounded-xl border-2 border-dashed border-slate-300 bg-slate-50 p-5 text-center space-y-3"
          >
            <input
              ref={fileInputRef}
              type="file"
              accept="image/png,image/jpeg,image/webp"
              className="hidden"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) handleFile(file);
              }}
            />

            {imageDataUrl ? (
              <div className="space-y-3">
                <img
                  src={imageDataUrl}
                  alt="Uploaded OCR preview"
                  className="mx-auto max-h-48 rounded-lg border border-slate-200 object-contain bg-white"
                />
                <p className="text-xs font-mono text-slate-600 truncate">{fileName}</p>
              </div>
            ) : (
              <div className="py-4 space-y-2">
                <ImageUp className="mx-auto h-9 w-9 text-slate-400" aria-hidden="true" />
                <p className="text-sm font-medium text-slate-800">
                  Drop an image here or choose a file
                </p>
                <p className="text-xs text-slate-500">Supports English &amp; Arabic · PNG, JPEG, or WEBP up to 5 MB</p>
              </div>
            )}

            <div className="flex flex-wrap items-center justify-center gap-2 pt-1">
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-800 hover:border-blue-600 hover:text-blue-700 transition-colors cursor-pointer"
              >
                {imageDataUrl ? 'Choose Different Image' : 'Select Image File'}
              </button>
              <button
                type="button"
                onClick={() => handleGenerateSampleImage('en')}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:border-slate-300 transition-colors cursor-pointer"
              >
                <FileText className="h-3.5 w-3.5 text-blue-700" aria-hidden="true" />
                <span>English Sample</span>
              </button>
              <button
                type="button"
                onClick={() => handleGenerateSampleImage('ar')}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:border-slate-300 transition-colors cursor-pointer"
              >
                <FileText className="h-3.5 w-3.5 text-emerald-700" aria-hidden="true" />
                <span>Arabic Sample</span>
              </button>
            </div>
          </div>
        ) : (
          <div className="space-y-4">
            {imageDataUrl && (
              <div className="flex items-center gap-3 rounded-xl border border-slate-200 bg-slate-50 p-3">
                <img
                  src={imageDataUrl}
                  alt="Scanned source image"
                  className="h-16 w-28 rounded-lg border border-slate-200 bg-white object-contain shrink-0"
                />
                <div className="min-w-0 space-y-1 text-xs">
                  <div className="font-semibold text-slate-900 truncate">{fileName || 'Uploaded image'}</div>
                  <div className="text-slate-600 flex flex-wrap items-center gap-2">
                    <span>Detected script: <strong className="text-slate-900">{detectedLanguage}</strong></span>
                    <span aria-hidden="true">·</span>
                    <span className="font-mono tabular-nums">{confidence.toFixed(1)}% OCR confidence</span>
                  </div>
                </div>
              </div>
            )}

            <div className="space-y-1.5">
              <label htmlFor="ocr-extracted-editor" className="block text-xs font-semibold text-slate-700">
                Extracted Text (editable before searching)
              </label>
              <textarea
                id="ocr-extracted-editor"
                dir="auto"
                rows={4}
                value={extractedText}
                onChange={(e) => setExtractedText(e.target.value)}
                className="w-full rounded-xl border border-slate-300 bg-white p-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none leading-relaxed"
                placeholder="Edit or refine extracted query terms..."
              />
              <p className="text-[11px] text-slate-500">
                You can remove noisy words, keep key course concepts, or wrap an exact phrase in quotes.
              </p>
            </div>
          </div>
        )}

        {error && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-800">
            {error}
          </div>
        )}

        <div className="flex items-center justify-between gap-3 pt-1">
          {step === 'review' ? (
            <button
              type="button"
              onClick={() => setStep('upload')}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 cursor-pointer"
            >
              <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Change Image</span>
            </button>
          ) : (
            <div />
          )}

          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 cursor-pointer"
            >
              Cancel
            </button>

            {step === 'upload' ? (
              <button
                type="button"
                disabled={!imageDataUrl || extracting}
                onClick={handleExtractText}
                className="inline-flex items-center gap-2 rounded-lg bg-blue-700 px-5 py-2 text-sm font-medium text-white hover:bg-blue-800 disabled:opacity-50 transition-colors cursor-pointer"
              >
                {extracting && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
                <span>{extracting ? 'Extracting Text...' : 'Extract Text'}</span>
              </button>
            ) : (
              <button
                type="button"
                disabled={!extractedText.trim() || searching}
                onClick={handleSearchEditedText}
                className="inline-flex items-center gap-2 rounded-lg bg-blue-700 px-5 py-2 text-sm font-medium text-white hover:bg-blue-800 disabled:opacity-50 transition-colors cursor-pointer"
              >
                {searching ? (
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                ) : (
                  <Search className="h-4 w-4" aria-hidden="true" />
                )}
                <span>{searching ? 'Searching...' : 'Search Courses'}</span>
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
