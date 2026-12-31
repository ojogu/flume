import { useEffect, useState } from 'react'
import { Film, Folder } from 'lucide-react'
import { cn } from '@/lib/utils'

interface JobThumbnailProps {
  src: string | null
  isFolder?: boolean
  className?: string
}

/** 16:9 preview with its space always reserved. Falls back to an icon if there is no image. */
export function JobThumbnail({ src, isFolder, className }: JobThumbnailProps) {
  const [failed, setFailed] = useState(false)
  useEffect(() => setFailed(false), [src])
  const Icon = isFolder ? Folder : Film

  return (
    <div
      className={cn(
        'relative flex aspect-video shrink-0 items-center justify-center overflow-hidden rounded-md bg-[var(--bg-subtle)]',
        className,
      )}
    >
      {src && !failed ? (
        <img
          src={src}
          alt=""
          width={320}
          height={180}
          className="h-full w-full object-cover"
          onError={() => setFailed(true)}
        />
      ) : (
        <Icon className="h-1/3 max-h-10 w-auto text-[var(--text-muted)]" aria-hidden="true" />
      )}
      {isFolder && src && !failed && (
        <span className="absolute bottom-0.5 right-0.5 rounded bg-black/75 p-0.5 text-white">
          <Folder className="h-3 w-3" aria-hidden="true" />
        </span>
      )}
    </div>
  )
}
