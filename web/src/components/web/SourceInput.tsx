import { useCallback, useRef, useState } from 'react'
import { Upload, Link as LinkIcon, X, FileVideo } from 'lucide-react'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { useWebStore } from '@/stores/webStore'
import { uploadFile } from '@/lib/web'
import { cn } from '@/lib/utils'

const MAX_ANON_BYTES = 3 * 1024 * 1024 * 1024

export function SourceInput() {
  const {
    sourceType,
    sourceUri,
    uploadedFile,
    session,
    setSourceType,
    setSourceUri,
    setUploadedFile,
  } = useWebStore()

  const [isDragging, setIsDragging] = useState(false)
  const [uploadProgress, setUploadProgress] = useState<number | null>(null)
  const [uploadError, setUploadError] = useState<string | null>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)

  const handleUpload = useCallback(
    async (file: File) => {
      if (!session) return
      setUploadError(null)

      if (file.size > MAX_ANON_BYTES) {
        setUploadError('That file is over 3 GB. Choose a smaller one, or paste a link instead.')
        return
      }

      setUploadProgress(0)
      try {
        const uri = await uploadFile(session.apiKey, file, setUploadProgress)
        setSourceUri(uri)
        setUploadedFile({ name: file.name, size: file.size, type: file.type })
        setUploadProgress(null)
      } catch (e) {
        setUploadError(e instanceof Error ? e.message : 'Upload failed. Please try again.')
        setUploadProgress(null)
      }
    },
    [session, setSourceUri, setUploadedFile],
  )

  const handleDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault()
      setIsDragging(false)
      const file = e.dataTransfer.files[0]
      if (file) handleUpload(file)
    },
    [handleUpload],
  )

  const handleFileChange = useCallback(
    (e: React.ChangeEvent<HTMLInputElement>) => {
      const file = e.target.files?.[0]
      if (file) handleUpload(file)
    },
    [handleUpload],
  )

  const clearFile = () => {
    setSourceUri('')
    setUploadedFile(null)
    setUploadProgress(null)
    setUploadError(null)
    if (fileInputRef.current) fileInputRef.current.value = ''
  }

  return (
    <div className="space-y-4">
      <div className="flex gap-1 rounded-lg bg-[var(--bg-subtle)] p-1">
        <button
          type="button"
          aria-pressed={sourceType === 'url'}
          onClick={() => { setSourceType('url'); clearFile() }}
          className={cn(
            'flex-1 flex items-center justify-center gap-2 min-h-11 rounded-md px-3 text-base font-medium transition-colors',
            sourceType === 'url'
              ? 'bg-[var(--bg-card)] text-[var(--text-primary)] shadow-sm'
              : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)]',
          )}
        >
          <LinkIcon className="h-4 w-4" />
          Paste a link
        </button>
        <button
          type="button"
          aria-pressed={sourceType === 'upload'}
          onClick={() => { setSourceType('upload'); setSourceUri('') }}
          className={cn(
            'flex-1 flex items-center justify-center gap-2 min-h-11 rounded-md px-3 text-base font-medium transition-colors',
            sourceType === 'upload'
              ? 'bg-[var(--bg-card)] text-[var(--text-primary)] shadow-sm'
              : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)]',
          )}
        >
          <Upload className="h-4 w-4" />
          Upload a file
        </button>
      </div>

      {sourceType === 'url' ? (
        <div className="space-y-2">
          <Label htmlFor="source-url">Video link</Label>
          <Input
            id="source-url"
            type="url"
            inputMode="url"
            autoComplete="off"
            placeholder="https://youtube.com/watch?v=…"
            aria-describedby="source-url-help"
            value={sourceUri}
            onChange={(e) => setSourceUri(e.target.value)}
          />
          <p id="source-url-help" className="text-sm text-[var(--text-muted)]">
            From YouTube, TikTok, X and other sites. The video has to be public.
          </p>
        </div>
      ) : (
        <div className="space-y-2">
          <p className="text-sm font-medium">Your file</p>
          {uploadedFile ? (
            <div className="flex items-center gap-3 rounded-lg border border-[var(--border-subtle)] p-3">
              <FileVideo className="h-5 w-5 text-[var(--text-muted)] shrink-0" />
              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium text-[var(--text-primary)] truncate">
                  {uploadedFile.name}
                </p>
                <p className="text-xs text-[var(--text-muted)]">
                  {(uploadedFile.size / 1024 / 1024).toFixed(1)} MB
                </p>
              </div>
              <button
                onClick={clearFile}
                aria-label="Remove file"
                className="flex size-11 items-center justify-center rounded-lg hover:bg-[var(--bg-subtle)]"
              >
                <X className="h-4 w-4 text-[var(--text-secondary)]" />
              </button>
            </div>
          ) : (
            <button
              type="button"
              onDragOver={(e) => { e.preventDefault(); setIsDragging(true) }}
              onDragLeave={() => setIsDragging(false)}
              onDrop={handleDrop}
              onClick={() => fileInputRef.current?.click()}
              className={cn(
                'flex w-full flex-col items-center gap-2 rounded-lg border-2 border-dashed p-8 transition-colors',
                isDragging
                  ? 'border-brand-text bg-[var(--brand-light)]'
                  : 'border-input hover:bg-[var(--bg-subtle)]',
              )}
            >
              <Upload className="h-8 w-8 text-[var(--text-muted)]" />
              <span className="text-base text-[var(--text-primary)]">Choose a file, or drop one here</span>
              <span className="text-sm text-[var(--text-muted)]">Up to 3 GB</span>
            </button>
          )}
          <input
            ref={fileInputRef}
            type="file"
            accept="video/*,audio/*,image/*"
            onChange={handleFileChange}
            className="hidden"
          />
          {uploadProgress !== null && (
            <div className="space-y-1">
              <div className="h-2 w-full overflow-hidden rounded-full bg-[var(--bg-subtle)]">
                <div
                  className="progress-fill h-full w-full bg-brand"
                  style={{ transform: `scaleX(${uploadProgress / 100})` }}
                />
              </div>
              <p className="text-sm tabular-nums text-[var(--text-secondary)]" role="status">
                Uploading, {uploadProgress}%
              </p>
            </div>
          )}
          {uploadError && (
            <p className="text-sm text-destructive" role="alert">{uploadError}</p>
          )}
        </div>
      )}
    </div>
  )
}
