import { useState } from 'react'
import { toast } from 'sonner'
import { getDownloadUrlForWeb } from '@/lib/web'

/** Opens a finished job's file in a new tab. */
export function useJobDownload(apiKey: string | null, jobId: string) {
  const [downloading, setDownloading] = useState(false)

  const download = async () => {
    if (downloading) return
    // Open the tab during the click. Phones block tabs opened after a network call.
    const tab = window.open('', '_blank')
    setDownloading(true)
    try {
      const url = await getDownloadUrlForWeb(apiKey, jobId)
      if (tab) tab.location.href = url
      else window.location.href = url
    } catch {
      tab?.close()
      toast.error("The download didn't start. Please try again.")
    } finally {
      setDownloading(false)
    }
  }

  return { download, downloading }
}
