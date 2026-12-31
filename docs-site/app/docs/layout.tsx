import { DocsLayout } from 'fumadocs-ui/layouts/docs';
import type { ReactNode } from 'react';
import { source } from '@/app/source';
import { Wordmark } from '@/components/common/Wordmark';

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <DocsLayout
      tree={source.pageTree}
      nav={{
        title: <Wordmark className="h-6" />,
        url: '/docs',
        transparentMode: 'top',
        children: (
          <div className="flex items-center gap-3 ml-auto">
            <a 
              href="https://flume.ojogulabs.xyz/login" 
              className="hidden md:flex items-center justify-center min-h-11 px-4 text-sm font-semibold text-white bg-brand rounded-lg hover:bg-brand-hover transition-colors"
            >
              Sign in
            </a>
          </div>
        )
      }}
      links={[
        { url: 'https://flume.ojogulabs.xyz/dashboard', text: 'Dashboard' },
        { url: '/docs/support', text: 'Support' },
      ]}
      sidebar={{
        defaultOpenLevel: 1,
        collapsible: true,
      }}
    >
      {children}
    </DocsLayout>
  );
}
