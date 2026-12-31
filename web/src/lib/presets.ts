export type ParamType =
  | 'timecode'
  | 'enum'
  | 'integer'
  | 'float'
  | 'boolean'
  | 'string'
  | 'url'
  | 'array'
  | 'object'

export interface ParamField {
  type: ParamType
  required: boolean
  default?: unknown
  values?: string[]
  min?: number
  max?: number
  placeholder?: string
  hint?: string
  items?: ParamField
  fields?: Record<string, ParamField>
}

export interface OperationDefinition {
  name: string
  label: string
  description: string
  icon: string
  category: 'transformative' | 'combinatory' | 'conversion'
  inputTypes: string[]
  outputType: string
  params: Record<string, ParamField>
}

export const OPERATIONS: OperationDefinition[] = [
  {
    name: 'download',
    label: 'Download',
    description: 'Save the original file, unchanged.',
    icon: 'Download',
    category: 'transformative',
    inputTypes: ['video', 'audio'],
    outputType: 'video',
    params: {},
  },
  {
    name: 'trim',
    label: 'Trim',
    description: 'Cut a clip from a longer video or audio file.',
    icon: 'Scissors',
    category: 'transformative',
    inputTypes: ['video', 'audio'],
    outputType: 'video',
    params: {
      start: { type: 'timecode', required: true, placeholder: '0:00', hint: 'Where to start the clip' },
      end: { type: 'timecode', required: false, placeholder: '1:30', hint: 'Where to stop (leave empty for end)' },
    },
  },
  {
    name: 'cut',
    label: 'Cut',
    description: 'Keep several parts and remove the rest.',
    icon: 'Scissors',
    category: 'transformative',
    inputTypes: ['video', 'audio'],
    outputType: 'video',
    params: {
      segments: {
        type: 'array',
        required: true,
        items: {
          type: 'object',
          required: true,
          fields: {
            start: { type: 'timecode', required: true, placeholder: '0:00' },
            end: { type: 'timecode', required: true, placeholder: '0:30' },
          },
        },
      },
    },
  },
  {
    name: 'compress',
    label: 'Compress',
    description: 'Make the file smaller.',
    icon: 'Minimize2',
    category: 'transformative',
    inputTypes: ['video', 'audio'],
    outputType: 'video',
    params: {
      quality: { type: 'enum', required: false, default: 'medium', values: ['low', 'medium', 'high'], hint: 'Lower = smaller file, lower quality' },
      resolution: { type: 'enum', required: false, values: ['360p', '480p', '720p', '1080p', '1440p', '4k'], hint: 'Leave empty to keep original' },
    },
  },
  {
    name: 'transcode',
    label: 'Change format',
    description: 'Convert to MP4, WebM or MOV.',
    icon: 'RefreshCw',
    category: 'transformative',
    inputTypes: ['video'],
    outputType: 'video',
    params: {
      format: { type: 'enum', required: true, values: ['mp4', 'webm', 'mov'], hint: 'Target container format' },
      resolution: { type: 'enum', required: false, values: ['360p', '480p', '720p', '1080p', '1440p', '4k'], hint: 'Leave empty to keep original' },
    },
  },
  {
    name: 'resize',
    label: 'Resize',
    description: 'Change the width, height or shape.',
    icon: 'Maximize2',
    category: 'transformative',
    inputTypes: ['video'],
    outputType: 'video',
    params: {
      width: { type: 'integer', required: false, min: 1, max: 7680, hint: 'Pixel width (must be even)' },
      height: { type: 'integer', required: false, min: 1, max: 4320, hint: 'Pixel height (must be even)' },
      preset: { type: 'enum', required: false, values: ['360p', '480p', '720p', '1080p', '1440p', '4k'], hint: 'Quality preset' },
      orientation: { type: 'enum', required: false, values: ['landscape', 'portrait', 'square'], hint: 'Aspect ratio' },
      resolution: { type: 'enum', required: false, values: ['360p', '480p', '720p', '1080p', '1440p', '4k'], hint: 'Resolution target' },
    },
  },
  {
    name: 'watermark',
    label: 'Watermark',
    description: 'Put your logo or image on the video.',
    icon: 'Droplets',
    category: 'transformative',
    inputTypes: ['video'],
    outputType: 'video',
    params: {
      image_url: { type: 'url', required: true, placeholder: 'https://example.com/logo.png', hint: 'Publicly accessible image URL' },
      position: { type: 'enum', required: false, default: 'bottom_right', values: ['top_left', 'top_right', 'bottom_left', 'bottom_right', 'center'] },
    },
  },
  {
    name: 'subtitle',
    label: 'Subtitle',
    description: 'Add subtitles from an SRT file.',
    icon: 'Subtitles',
    category: 'transformative',
    inputTypes: ['video'],
    outputType: 'video',
    params: {
      file_url: { type: 'url', required: false, placeholder: 'https://example.com/subs.srt', hint: 'URL to SRT subtitle file' },
      auto: { type: 'boolean', required: false, default: false, hint: 'Auto-generate (not yet available)' },
    },
  },
  {
    name: 'mute',
    label: 'Mute',
    description: 'Remove the audio track from a video.',
    icon: 'VolumeX',
    category: 'transformative',
    inputTypes: ['video'],
    outputType: 'video',
    params: {},
  },
  {
    name: 'meme',
    label: 'Meme',
    description: 'Add a caption above or below the picture.',
    icon: 'MessageSquare',
    category: 'transformative',
    inputTypes: ['video', 'audio', 'image'],
    outputType: 'video',
    params: {
      caption: { type: 'string', required: false, placeholder: 'Your caption here', hint: 'Text to overlay' },
      position: { type: 'enum', required: false, default: 'top', values: ['top', 'bottom'] },
    },
  },
  {
    name: 'join',
    label: 'Join',
    description: 'Put two or more clips into one video.',
    icon: 'Link',
    category: 'combinatory',
    inputTypes: ['video', 'audio'],
    outputType: 'video',
    params: {
      clips: {
        type: 'array',
        required: true,
        items: { type: 'url', required: true, placeholder: 'https://example.com/clip.mp4' },
      },
      resolution: { type: 'enum', required: false, values: ['480p', '720p', '1080p', '1440p', '4k'], hint: 'Uniform output resolution' },
    },
  },
  {
    name: 'extract_audio',
    label: 'Extract audio',
    description: 'Pull the audio track from any video.',
    icon: 'Music',
    category: 'conversion',
    inputTypes: ['video'],
    outputType: 'audio',
    params: {
      format: { type: 'enum', required: false, default: 'mp3', values: ['mp3', 'aac'] },
    },
  },
  {
    name: 'thumbnail',
    label: 'Thumbnail',
    description: 'Grab a single frame as an image.',
    icon: 'Camera',
    category: 'conversion',
    inputTypes: ['video'],
    outputType: 'image',
    params: {
      timestamp: { type: 'timecode', required: true, placeholder: '0:30', hint: 'The frame to capture' },
    },
  },
  {
    name: 'gif',
    label: 'Make GIF',
    description: 'Create an animated GIF from a video clip.',
    icon: 'Image',
    category: 'conversion',
    inputTypes: ['video'],
    outputType: 'gif',
    params: {
      start: { type: 'timecode', required: true, placeholder: '0:00', hint: 'When to start the GIF' },
      end: { type: 'timecode', required: false, placeholder: '0:05', hint: 'When to stop (empty = end of video)' },
      fps: { type: 'integer', required: false, default: 15, min: 1, max: 30, hint: 'Frames per second' },
    },
  },
]

export function getOperation(name: string): OperationDefinition | undefined {
  return OPERATIONS.find((op) => op.name === name)
}

export function getOperationsByCategory(): Record<string, OperationDefinition[]> {
  const grouped: Record<string, OperationDefinition[]> = {}
  for (const op of OPERATIONS) {
    if (!grouped[op.category]) grouped[op.category] = []
    grouped[op.category].push(op)
  }
  return grouped
}

export const CATEGORY_LABELS: Record<string, string> = {
  transformative: 'Change the video',
  combinatory: 'Put clips together',
  conversion: 'Take something out of it',
}

export function getDefaultParams(op: OperationDefinition): Record<string, unknown> {
  const params: Record<string, unknown> = {}
  for (const [key, field] of Object.entries(op.params)) {
    if (field.default !== undefined) {
      params[key] = field.default
    } else if (field.type === 'array') {
      params[key] = []
    } else if (field.type === 'boolean') {
      params[key] = false
    }
  }
  return params
}

export function validateRequiredParams(
  op: OperationDefinition,
  params: Record<string, unknown>,
): string[] {
  const errors: string[] = []
  for (const [key, field] of Object.entries(op.params)) {
    if (!field.required) continue
    const val = params[key]
    if (val === undefined || val === null || val === '') {
      errors.push(`Fill in “${words(key)}”`)
    }
    if (field.type === 'array') {
      if (Array.isArray(val) && val.length === 0) {
        errors.push(`Add at least one of “${words(key)}”`)
      } else if (key === 'clips' && Array.isArray(val) && val.length < 2) {
        errors.push('Add at least two clips')
      }
    }
  }
  return errors
}

// ── Plain-language descriptions of a finished or running job ─────────────────

export interface PipelineStepSpec {
  operation: string
  params?: Record<string, unknown> | null
}

/**
 * Show a time as "0:10" or "1:02:03". The API stores times as seconds even when
 * the user typed "0:10", so numbers are the normal case here.
 */
export function formatTimecode(value: unknown): string | null {
  if (value === null || value === undefined || value === '') return null
  const seconds = typeof value === 'number' ? value : Number(value)
  if (Number.isNaN(seconds)) return String(value)
  // Round to tenths first, so 59.97 carries over to 1:00 instead of reading 0:60.
  const tenths = Math.max(0, Math.round(seconds * 10))
  const whole = Math.floor(tenths / 10)
  const fraction = tenths % 10
  const hours = Math.floor(whole / 3600)
  const mins = Math.floor((whole % 3600) / 60)
  const secs = String(whole % 60).padStart(2, '0') + (fraction ? `.${fraction}` : '')
  return hours > 0 ? `${hours}:${String(mins).padStart(2, '0')}:${secs}` : `${mins}:${secs}`
}

const words = (value: unknown) => String(value).replace(/_/g, ' ')

function describeRange(verb: string, params: Record<string, unknown>): string {
  const start = formatTimecode(params.start) ?? '0:00'
  const end = formatTimecode(params.end)
  return `${verb} from ${start} to ${end ?? 'the end'}`
}

/** One sentence for one step, written the way you would tell a friend. */
export function describeOperation(step: PipelineStepSpec): string {
  const p = step.params ?? {}
  switch (step.operation) {
    case 'download':
      return 'Saved the original file'
    case 'trim':
      return describeRange('Trimmed', p)
    case 'cut': {
      const segments = Array.isArray(p.segments) ? (p.segments as Record<string, unknown>[]) : []
      if (segments.length === 0) return 'Kept the parts you chose'
      const parts = segments.map(
        (s) => `${formatTimecode(s.start) ?? '0:00'} to ${formatTimecode(s.end) ?? 'the end'}`,
      )
      return `Kept ${parts.join(', ')} and removed the rest`
    }
    case 'compress': {
      const quality = p.quality ? ` at ${words(p.quality)} quality` : ''
      return `Made the file smaller${quality}${p.resolution ? `, ${words(p.resolution)}` : ''}`
    }
    case 'transcode': {
      const format = p.format === 'webm' ? 'WebM' : p.format ? String(p.format).toUpperCase() : 'a new format'
      return `Converted to ${format}${p.resolution ? ` at ${words(p.resolution)}` : ''}`
    }
    case 'resize': {
      const size =
        p.width && p.height
          ? `${p.width} × ${p.height}`
          : p.width
            ? `${p.width} pixels wide`
            : p.height
              ? `${p.height} pixels tall`
              : (p.resolution ?? p.preset)
      const target = [size && words(size), p.orientation && words(p.orientation)].filter(Boolean)
      return target.length > 0 ? `Resized to ${target.join(', ')}` : 'Resized'
    }
    case 'watermark':
      return p.position ? `Added a watermark, ${words(p.position)}` : 'Added a watermark'
    case 'subtitle':
      return 'Added subtitles'
    case 'mute':
      return 'Removed the sound'
    case 'meme':
      return p.caption ? `Added the caption “${p.caption}”` : 'Added a caption'
    case 'join': {
      const count = Array.isArray(p.clips) ? p.clips.length : 0
      return count > 1 ? `Joined ${count} clips` : 'Joined your clips'
    }
    case 'extract_audio':
      return `Took out the audio${p.format ? ` as ${String(p.format).toUpperCase()}` : ''}`
    case 'thumbnail': {
      const at = formatTimecode(p.timestamp)
      return at ? `Took a picture at ${at}` : 'Took a picture from the video'
    }
    case 'gif':
      return describeRange('Made a GIF', p)
    default: {
      const text = words(step.operation)
      return text.charAt(0).toUpperCase() + text.slice(1)
    }
  }
}

const TO_REQUEST: Record<string, string> = {
  Saved: 'Save',
  Trimmed: 'Trim',
  Kept: 'Keep',
  Made: 'Make',
  Converted: 'Convert',
  Resized: 'Resize',
  Added: 'Add',
  Removed: 'Remove',
  Joined: 'Join',
  Took: 'Take',
}

/** "Trimmed from 0:10" becomes "Trim from 0:10", for jobs that have not finished. */
function asRequest(sentence: string): string {
  return sentence
    .replace(/^\w+/, (verb) => TO_REQUEST[verb] ?? verb)
    .replace(/ and removed the rest$/, ' and remove the rest')
}

/**
 * What a job did, or what it was asked to do if it has not finished.
 * Every job starts by fetching the source. That only matters to the reader when
 * it is all the job did.
 */
export function describeJob(steps: unknown[] | null | undefined, finished = true): string[] {
  const specs = (steps ?? []) as PipelineStepSpec[]
  const chosen = specs.filter((s) => s.operation !== 'download')
  return (chosen.length > 0 ? chosen : specs.slice(0, 1))
    .map(describeOperation)
    .map((line) => (finished ? line : asRequest(line)))
}

const IN_PROGRESS: Record<string, string> = {
  download: 'Getting your video',
  trim: 'Trimming it',
  cut: 'Cutting out the parts you chose',
  compress: 'Making it smaller',
  transcode: 'Changing the format',
  resize: 'Resizing it',
  watermark: 'Adding the watermark',
  subtitle: 'Adding the subtitles',
  mute: 'Removing the sound',
  meme: 'Adding the caption',
  join: 'Joining the clips',
  extract_audio: 'Taking out the audio',
  thumbnail: 'Taking the picture',
  gif: 'Making the GIF',
}

/** What a step is doing right now, for progress lists. */
export function describeStepInProgress(operation: string): string {
  return IN_PROGRESS[operation] ?? 'Working on your video'
}
