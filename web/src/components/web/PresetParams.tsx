import { useId } from 'react'
import { Plus, Trash2 } from 'lucide-react'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Switch } from '@/components/ui/switch'
import {
  Select, SelectTrigger, SelectValue, SelectContent, SelectItem,
} from '@/components/ui/select'
import { useWebStore } from '@/stores/webStore'
import { getOperation, type ParamField } from '@/lib/presets'
import { buttonVariants } from '@/components/ui/button'
import { cn } from '@/lib/utils'

function TimecodeInput({
  value,
  onChange,
  placeholder,
  label,
  required,
}: {
  value: string
  onChange: (v: string) => void
  placeholder?: string
  label: string
  required?: boolean
}) {
  const id = useId()
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>
        {label}
        {required && <span className="font-normal text-[var(--text-muted)]">(needed)</span>}
      </Label>
      <Input
        id={id}
        placeholder={placeholder ?? '0:00'}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </div>
  )
}

function EnumSelect({
  value,
  onChange,
  values,
  label,
  required,
}: {
  value: string
  onChange: (v: string) => void
  values: string[]
  label: string
  required?: boolean
}) {
  const id = useId()
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>
        {label}
        {required && <span className="font-normal text-[var(--text-muted)]">(needed)</span>}
      </Label>
      <Select value={value ?? ''} onValueChange={onChange}>
        <SelectTrigger id={id} className="w-full">
          <SelectValue>
            {(v: string | null) => (v ? v.replace(/_/g, ' ') : 'Choose one')}
          </SelectValue>
        </SelectTrigger>
        <SelectContent>
          {values.map((v) => (
            <SelectItem key={v} value={v}>{v.replace(/_/g, ' ')}</SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  )
}

function NumberInput({
  value,
  onChange,
  min,
  max,
  label,
  required,
}: {
  value: number | undefined
  onChange: (v: number | undefined) => void
  min?: number
  max?: number
  label: string
  required?: boolean
}) {
  const id = useId()
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>
        {label}
        {required && <span className="font-normal text-[var(--text-muted)]">(needed)</span>}
      </Label>
      <Input
        id={id}
        type="number"
        value={value ?? ''}
        min={min}
        max={max}
        onChange={(e) => {
          const v = e.target.value === '' ? undefined : Number(e.target.value)
          onChange(v)
        }}
      />
      {(min !== undefined || max !== undefined) && (
        <p className="text-xs text-[var(--text-muted)]">
          {min !== undefined && max !== undefined
            ? `${min} – ${max}`
            : min !== undefined
              ? `Min: ${min}`
              : `Max: ${max}`}
        </p>
      )}
    </div>
  )
}

function TextInput({
  value,
  onChange,
  placeholder,
  label,
  required,
  type = 'text',
}: {
  value: string
  onChange: (v: string) => void
  placeholder?: string
  label: string
  required?: boolean
  type?: string
}) {
  const id = useId()
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>
        {label}
        {required && <span className="font-normal text-[var(--text-muted)]">(needed)</span>}
      </Label>
      <Input
        id={id}
        type={type}
        placeholder={placeholder}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </div>
  )
}

function BooleanSwitch({
  value,
  onChange,
  label,
}: {
  value: boolean
  onChange: (v: boolean) => void
  label: string
}) {
  const id = useId()
  return (
    <div className="flex items-center justify-between">
      <Label htmlFor={id}>{label}</Label>
      <Switch id={id} checked={value} onCheckedChange={onChange} />
    </div>
  )
}

function ArrayField({
  value,
  onChange,
  field,
  label,
  required,
}: {
  value: unknown[]
  onChange: (v: unknown[]) => void
  field: ParamField
  label: string
  required?: boolean
}) {
  const items = Array.isArray(value) ? value : []

  const addItem = () => {
    if (field.items?.type === 'object' && field.items.fields) {
      const obj: Record<string, unknown> = {}
      for (const [k, f] of Object.entries(field.items.fields)) {
        obj[k] = f.default ?? ''
      }
      onChange([...items, obj])
    } else {
      onChange([...items, ''])
    }
  }

  const removeItem = (idx: number) => {
    onChange(items.filter((_, i) => i !== idx))
  }

  const updateItem = (idx: number, val: unknown) => {
    const next = [...items]
    next[idx] = val
    onChange(next)
  }

  return (
    <div className="space-y-2">
      <Label>
        {label}
        {required && <span className="font-normal text-[var(--text-muted)]">(needed)</span>}
      </Label>
      <div className="space-y-2">
        {items.map((item, idx) => (
          <div key={idx} className="flex gap-2 items-start">
            <div className="flex-1">
              {field.items?.type === 'object' && field.items.fields ? (
                <div className="flex gap-2">
                  {Object.entries(field.items.fields).map(([k, f]) => (
                    <div key={k} className="flex-1">
                      <TimecodeInput
                        value={String((item as Record<string, unknown>)[k] ?? '')}
                        onChange={(v) => {
                          const obj = { ...(item as Record<string, unknown>), [k]: v }
                          updateItem(idx, obj)
                        }}
                        placeholder={f.placeholder}
                        label={k}
                        required={f.required}
                      />
                    </div>
                  ))}
                </div>
              ) : (
                <Input
                  type="url"
                  aria-label={`${label} ${idx + 1}`}
                  placeholder={field.items?.placeholder ?? 'https://...'}
                  value={String(item ?? '')}
                  onChange={(e) => updateItem(idx, e.target.value)}
                />
              )}
            </div>
            <button
              type="button"
              onClick={() => removeItem(idx)}
              aria-label={`Remove ${label.toLowerCase()} ${idx + 1}`}
              className={cn(
                buttonVariants({ variant: 'ghost', size: 'icon' }),
                field.items?.type === 'object' && 'mt-5',
              )}
            >
              <Trash2 aria-hidden="true" />
            </button>
          </div>
        ))}
      </div>
      <button
        type="button"
        onClick={addItem}
        className={buttonVariants({ variant: 'outline' })}
      >
        <Plus className="h-4 w-4" />
        Add {label.toLowerCase().replace(/s$/, '')}
      </button>
    </div>
  )
}

function ParamFieldRenderer({
  name,
  field,
  value,
  onChange,
}: {
  name: string
  field: ParamField
  value: unknown
  onChange: (v: unknown) => void
}) {
  const label = name.replace(/_/g, ' ').replace(/^\w/, (c) => c.toUpperCase())

  switch (field.type) {
    case 'timecode':
      return (
        <TimecodeInput
          value={String(value ?? '')}
          onChange={onChange}
          placeholder={field.placeholder}
          label={label}
          required={field.required}
        />
      )
    case 'enum':
      return (
        <EnumSelect
          value={String(value ?? '')}
          onChange={onChange}
          values={field.values ?? []}
          label={label}
          required={field.required}
        />
      )
    case 'integer':
    case 'float':
      return (
        <NumberInput
          value={value as number | undefined}
          onChange={onChange}
          min={field.min}
          max={field.max}
          label={label}
          required={field.required}
        />
      )
    case 'boolean':
      return (
        <BooleanSwitch
          value={Boolean(value)}
          onChange={onChange}
          label={label}
        />
      )
    case 'url':
      return (
        <TextInput
          value={String(value ?? '')}
          onChange={onChange}
          placeholder={field.placeholder}
          label={label}
          required={field.required}
          type="url"
        />
      )
    case 'array':
      return (
        <ArrayField
          value={(value as unknown[]) ?? []}
          onChange={onChange}
          field={field}
          label={label}
          required={field.required}
        />
      )
    case 'string':
    default:
      return (
        <TextInput
          value={String(value ?? '')}
          onChange={onChange}
          placeholder={field.placeholder}
          label={label}
          required={field.required}
        />
      )
  }
}

export function PresetParams() {
  const { selectedPreset, presetParams, setPresetParam } = useWebStore()
  if (!selectedPreset) return null

  const op = getOperation(selectedPreset)
  if (!op) return null

  const entries = Object.entries(op.params)
  if (entries.length === 0) {
    return (
      <p className="text-sm text-[var(--text-muted)]">
        Nothing to set up for this one.
      </p>
    )
  }

  return (
    <div className="space-y-4">
      {entries.map(([key, field]) => (
        <div key={key} className="space-y-1.5">
          <ParamFieldRenderer
          name={key}
          field={field}
          value={presetParams[key] ?? field.default}
          onChange={(v) => setPresetParam(key, v)}
          />
          {field.hint && <p className="text-sm text-[var(--text-muted)]">{field.hint}</p>}
        </div>
      ))}
    </div>
  )
}
