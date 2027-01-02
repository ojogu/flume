'use client';

import { useTheme } from 'next-themes';
import { useEffect, useState } from 'react';
import { cn } from '@/lib/utils';

interface WordmarkProps {
  variant?: 'light' | 'dark' | 'auto';
  className?: string;
}

export function Wordmark({ variant = 'auto', className }: WordmarkProps) {
  const { resolvedTheme } = useTheme();
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  const currentVariant = variant === 'auto' ? (resolvedTheme === 'dark' ? 'dark' : 'light') : variant;

  // Render a placeholder or nothing if not mounted to avoid hydration mismatch
  if (!mounted && variant === 'auto') {
    return <div className={cn("h-8 w-32 bg-muted animate-pulse rounded", className)} />;
  }

  const textColor = currentVariant === 'dark' ? 'var(--brand-mid)' : 'var(--brand-hover)';

  return (
    <svg
      viewBox="0 0 124 32"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      role="img"
      aria-label="Flume"
      className={cn("h-8 w-auto", className)}
    >
      {/* Three-stripe mark */}
      <path d="M0 11 L8 5 L26 5 L18 11 Z" fill="var(--brand-light)" />
      <path d="M0 19 L8 13 L26 13 L18 19 Z" fill="var(--brand-mid)" />
      <path d="M0 27 L8 21 L26 21 L18 27 Z" fill="var(--brand)" />

      {/* "flume" in Anybody (700, width 110), as outlines so it never waits for a font */}
      <path fill={textColor} d="M37.78 24H42.17V12.19H46.72V9.22H42.17V8.81Q42.17 7.75 43.14 7.41Q44.1 7.08 46.36 7.08H46.81V4.24H46.34Q42.22 4.24 40 5.25Q37.78 6.25 37.78 8.8V9.22H34.36V12.19H37.78ZM49.42 24H53.83V4.38H49.42ZM68.47 24H71.86V9.22H67.47V21.5ZM60.88 9.21H56.48V17.13Q56.48 20.43 57.78 22.28Q59.08 24.13 62.15 24.13Q65.73 24.13 67.69 22.08Q69.64 20.04 69.64 18.12L67.49 17.12Q67.49 18.93 66.38 20.04Q65.27 21.14 63.72 21.14Q62.27 21.14 61.58 20.24Q60.88 19.33 60.88 16.89ZM74.57 24H78.97V11.53L77.99 9.22H74.57ZM84.37 24H88.77V15.51Q88.77 12.78 87.6 10.93Q86.43 9.09 83.36 9.09Q80.63 9.09 78.57 11.06Q76.51 13.02 76.51 15.24L78.93 16.08Q78.93 14.12 79.78 13.1Q80.63 12.08 81.95 12.08Q83.21 12.08 83.79 12.97Q84.37 13.86 84.37 15.91ZM94.13 24H98.52V15.51Q98.52 12.79 97.38 10.94Q96.24 9.09 93.17 9.09Q90.44 9.09 88.38 11.09Q86.31 13.08 86.31 15.24L88.75 16.08Q88.75 14.12 89.59 13.1Q90.44 12.08 91.76 12.08Q93.02 12.08 93.57 12.97Q94.13 13.86 94.13 15.91ZM109.12 24.14V21.37Q107.24 21.37 106.11 20.35Q104.97 19.36 104.97 16.62Q104.97 13.83 106.11 12.83Q107.26 11.83 109.03 11.83Q110.84 11.83 111.88 12.73Q112.65 13.48 112.82 15.26H104.57V17.88H117.17Q117.26 17.31 117.26 16.6Q117.26 13.08 115.34 11.06Q113.38 9.06 109.02 9.06Q104.82 9.06 102.79 11.03Q100.74 12.99 100.74 16.61Q100.74 20.16 102.77 22.16Q104.78 24.14 109.12 24.14ZM109.12 21.37V24.14Q111.47 24.14 112.88 23.73Q114.28 23.32 115.34 22.46Q116.4 21.62 116.72 20.31L112.86 19.04Q112.55 19.78 112.12 20.33Q111.69 20.88 110.95 21.13Q110.22 21.37 109.12 21.37Z" />
    </svg>
  );
}
