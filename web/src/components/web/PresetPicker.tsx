import { useRef } from 'react'
import {
  Scissors, Minimize2, RefreshCw, Maximize2, Droplets,
  Subtitles, VolumeX, MessageSquare, Link as LinkIcon,
  Music, Camera, Image, Download,
} from 'lucide-react'
import { useWebStore } from '@/stores/webStore'
import { OPERATIONS, CATEGORY_LABELS, getOperation, type OperationDefinition } from '@/lib/presets'
import { Button } from '@/components/ui/button'

const ICON_MAP: Record<string, React.ComponentType<{ className?: string }>> = {
  Scissors, Minimize2, RefreshCw, Maximize2, Droplets,
  Subtitles, VolumeX, MessageSquare, Link: LinkIcon,
  Music, Camera, Image, Download,
}

function OptionText({ op }: { op: OperationDefinition }) {
  const Icon = ICON_MAP[op.icon] ?? Scissors
  return (
    <>
      <Icon className="mt-0.5 h-5 w-5 shrink-0 text-[var(--text-secondary)]" aria-hidden="true" />
      <span className="min-w-0 flex-1">
        <span className="block font-semibold text-[var(--text-primary)]">{op.label}</span>
        <span className="block text-sm text-[var(--text-secondary)]">{op.description}</span>
      </span>
    </>
  )
}

/** The full list until something is chosen, then just the choice, so its settings are in view. */
export function PresetPicker() {
  const { selectedPreset, selectPreset } = useWebStore()
  // The clicked option disappears, so hand keyboard focus to the button that replaces it.
  const pickedHere = useRef(false)
  const selected = selectedPreset ? getOperation(selectedPreset) : undefined

  if (selected) {
    return (
      <div className="flex items-center gap-3 rounded-lg bg-[var(--brand-light)] py-2 pl-3 pr-2">
        <div className="flex min-w-0 flex-1 items-start gap-3">
          <OptionText op={selected} />
        </div>
        <Button variant="outline" autoFocus={pickedHere.current} onClick={() => selectPreset(null)}>
          Change
        </Button>
      </div>
    )
  }

  return (
    <div className="space-y-6">
      {Object.entries(CATEGORY_LABELS).map(([key, label]) => (
        <div key={key}>
          <h3 className="mb-1 px-3 text-sm font-medium text-[var(--text-muted)]">{label}</h3>
          <div className="grid gap-1 sm:grid-cols-2">
            {OPERATIONS.filter((op) => op.category === key).map((op) => (
              <button
                key={op.name}
                type="button"
                onClick={() => {
                  pickedHere.current = true
                  selectPreset(op.name)
                }}
                className="flex w-full items-start gap-3 rounded-lg px-3 py-2.5 text-left transition-colors duration-150 hover:bg-[var(--bg-subtle)]"
              >
                <OptionText op={op} />
              </button>
            ))}
          </div>
        </div>
      ))}
    </div>
  )
}
