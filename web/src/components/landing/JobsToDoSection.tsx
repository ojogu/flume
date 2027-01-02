import { Link } from 'react-router-dom'

// Grouped by what someone wants, not by how Flume does it. `op` matches a name in lib/presets.ts.
const groups = [
  {
    title: 'Make it shorter',
    jobs: [
      { op: 'trim', label: 'Trim the start or end' },
      { op: 'cut', label: 'Keep only the best parts' },
      { op: 'gif', label: 'Turn a moment into a GIF' },
    ],
  },
  {
    title: 'Make it fit',
    jobs: [
      { op: 'compress', label: 'Make the file smaller' },
      { op: 'resize', label: 'Change its size or shape' },
      { op: 'transcode', label: 'Convert to MP4, WebM or MOV' },
    ],
  },
  {
    title: 'Take something out',
    jobs: [
      { op: 'extract_audio', label: 'Save just the audio' },
      { op: 'thumbnail', label: 'Grab one frame as a picture' },
      { op: 'mute', label: 'Remove the sound' },
      { op: 'download', label: 'Save the original video' },
    ],
  },
  {
    title: 'Add to it',
    jobs: [
      { op: 'subtitle', label: 'Put subtitles on it' },
      { op: 'watermark', label: 'Add your logo' },
      { op: 'meme', label: 'Write a caption on it' },
      { op: 'join', label: 'Join clips together' },
    ],
  },
]

export function JobsToDoSection() {
  return (
    <section className="bg-[var(--bg-subtle)] py-16 sm:py-24">
      <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8">
        <h2 className="text-display text-3xl sm:text-4xl">What do you need to do?</h2>
        <div className="mt-10 space-y-10">
          {groups.map((group) => (
            <div key={group.title} className="grid gap-2 md:grid-cols-[14rem_1fr] md:gap-8">
              <h3 className="text-lg text-[var(--text-secondary)] md:pt-2">{group.title}</h3>
              <ul className="flex flex-col md:flex-row md:flex-wrap md:gap-x-10">
                {group.jobs.map((job) => (
                  <li key={job.op}>
                    <Link
                      to={`/web?do=${job.op}`}
                      className="inline-flex min-h-11 items-center text-xl font-semibold underline decoration-[var(--border-strong)] decoration-2 underline-offset-[6px] transition-colors hover:text-brand hover:decoration-current sm:text-2xl"
                    >
                      {job.label}
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}
