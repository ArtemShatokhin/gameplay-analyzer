import type { ReactNode, SVGProps } from "react";

/** One authored icon set: 16 px grid, 1.5 px round strokes, current colour. */
function Svg({ children, size = 16, ...rest }: SVGProps<SVGSVGElement> & { size?: number; children: ReactNode }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 16 16"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.5}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      {...rest}
    >
      {children}
    </svg>
  );
}

type P = { size?: number };

export const Icon = {
  /** The brand mark: Sensor Tower's icon from its logo (ST_Logo_Black), without the wordmark.
   *  Filled, not drawn on the 16 px stroke grid; the view box is the icon's own bounds. */
  Mark: ({ size = 32 }: P) => (
    <svg width={size} height={size} viewBox="0 0 278.89 278.89" fill="currentColor" aria-hidden="true">
      <path d="m153.7 262.75c26.71-2.34 57.44-15.99 79.32-41.31 24.56-28.44 34.4-61.58 29.79-98.78-7.58-61.09-64.26-115.83-139.27-106.78-63.72 7.67-116.11 65.4-107.76 138.27 7.51 65.48 62.63 105.14 109.28 108.41.17-2.2.33-4.39.49-6.58.49-6.47.99-12.94 1.44-19.41.27-3.87.38-7.74.66-11.61.35-4.65.88-9.29 1.22-13.93.54-7.09.96-14.2 1.45-21.31.52-7.73 1.05-15.47 1.59-23.19.27-3.87.6-7.73.92-11.6.18-2.25.28-4.44-2.23-5.66-.34-.16-.57-.54-.85-.82-4.31-4.38-4.95-10.85-1.75-16.21 2.71-4.54 9.6-7.73 15.32-5.71 5.39 1.9 8.55 5.62 9.36 11.18.72 5.06-1.27 9.14-5.26 12.27-.56.43-1.12.84-1.61 1.22 2.64 37.27 5.27 74.4 7.9 111.54m-13.96 16.15c-38.93-.77-72.35-14.14-99.51-41.67-27.87-28.23-41.33-62.66-40.17-102.25 1.06-36.69 14.82-68.45 40.96-94.3 28.79-28.48 63.85-42.09 104.31-40.55 71.6 2.71 134.13 61.48 133.47 141.03-.3 35.86-13.05 67.38-37.74 93.51-27.5 29.08-61.7 43.4-101.33 44.23" />
      <path d="m172.21 209.64c-.89-7.11-1.81-14.12-2.46-21.22 16.31-10.76 25.69-25.8 27.14-45.2 1.14-15.49-3.49-29.46-13.7-41.33-23.27-27.03-63.26-26.39-86.06-1.87-12.3 13.24-17.28 29.18-14.88 47.09 2.4 17.86 11.71 31.52 26.78 41.4-.83 7.01-1.65 13.99-2.48 20.99-27.03-11.71-48.4-42.4-44.59-78.11 4.33-40.43 37.49-69.22 76.24-69.85 37.65-.62 69.86 25.63 77.35 61.9 7.89 38.31-13.47 72.6-43.33 86.19" />
    </svg>
  ),
  Games: (p: P) => (
    <Svg {...p}>
      <rect x="2.25" y="2.25" width="4.75" height="4.75" rx="1.25" />
      <rect x="9" y="2.25" width="4.75" height="4.75" rx="1.25" />
      <rect x="2.25" y="9" width="4.75" height="4.75" rx="1.25" />
      <rect x="9" y="9" width="4.75" height="4.75" rx="1.25" />
    </Svg>
  ),
  Costs: (p: P) => (
    <Svg {...p}>
      <ellipse cx="8" cy="4.25" rx="5" ry="2" />
      <path d="M3 4.25v3.75c0 1.1 2.24 2 5 2s5-.9 5-2V4.25" />
      <path d="M3 8v3.75c0 1.1 2.24 2 5 2s5-.9 5-2V8" />
    </Svg>
  ),
  Search: (p: P) => (
    <Svg {...p}>
      <circle cx="7" cy="7" r="4.25" />
      <path d="m10.25 10.25 3.25 3.25" />
    </Svg>
  ),
  Film: (p: P) => (
    <Svg {...p}>
      <rect x="2.25" y="3" width="11.5" height="10" rx="2" />
      <path d="M5.25 3v10M10.75 3v10M2.25 6.25h3M2.25 9.75h3M10.75 6.25h3M10.75 9.75h3" />
    </Svg>
  ),
  Retry: (p: P) => (
    <Svg {...p}>
      <path d="M13 8a5 5 0 1 1-1.46-3.54" />
      <path d="M13 2.75v2.5h-2.5" />
    </Svg>
  ),
  Play: (p: P) => (
    <Svg {...p}>
      <path d="M5 3.5v9l7.5-4.5z" fill="currentColor" />
    </Svg>
  ),
  Chat: (p: P) => (
    <Svg {...p}>
      <path d="M3 4.5A2 2 0 0 1 5 2.5h6a2 2 0 0 1 2 2v4.5a2 2 0 0 1-2 2H7.5L4.5 13.5V11H5a2 2 0 0 1-2-2z" />
    </Svg>
  ),
  Arrow: (p: P) => (
    <Svg {...p}>
      <path d="M3 8h10M9 4l4 4-4 4" />
    </Svg>
  ),
  Back: (p: P) => (
    <Svg {...p}>
      <path d="M10 3.5 5.5 8l4.5 4.5" />
    </Svg>
  ),
  Forward: (p: P) => (
    <Svg {...p}>
      <path d="M6 3.5 10.5 8 6 12.5" />
    </Svg>
  ),
  Upload: (p: P) => (
    <Svg {...p}>
      <path d="M8 10.5V2.75M4.75 6 8 2.75 11.25 6" />
      <path d="M2.75 10v1.75a1.5 1.5 0 0 0 1.5 1.5h7.5a1.5 1.5 0 0 0 1.5-1.5V10" />
    </Svg>
  ),
  Check: (p: P) => (
    <Svg {...p}>
      <path d="m3.25 8.5 3 3 6.5-7" />
    </Svg>
  ),
  Alert: (p: P) => (
    <Svg {...p}>
      <path d="M8 2.5 14 13H2z" />
      <path d="M8 6.75v2.75" />
      <circle cx="8" cy="11.25" r=".4" fill="currentColor" />
    </Svg>
  ),
  Half: (p: P) => (
    <Svg {...p}>
      <circle cx="8" cy="8" r="5.25" />
      <path d="M8 2.75v10.5a5.25 5.25 0 0 0 0-10.5z" fill="currentColor" stroke="none" />
    </Svg>
  ),
  Question: (p: P) => (
    <Svg {...p}>
      <circle cx="8" cy="8" r="5.25" />
      <path d="M6.5 6.5a1.5 1.5 0 1 1 2.1 1.38c-.38.17-.6.53-.6.94v.18" />
      <circle cx="8" cy="11" r=".4" fill="currentColor" />
    </Svg>
  ),
  Close: (p: P) => (
    <Svg {...p}>
      <path d="m4 4 8 8M12 4l-8 8" />
    </Svg>
  ),
  Expand: (p: P) => (
    <Svg {...p}>
      <path d="M9.5 2.75h3.75V6.5M6.5 13.25H2.75V9.5M13.25 2.75 9.25 6.75M2.75 13.25l4-4" />
    </Svg>
  ),
  Collapse: (p: P) => (
    <Svg {...p}>
      <path d="M13.25 2.75l-4 4M9.25 3.5v3.25h3.25M2.75 13.25l4-4M6.75 12.5V9.25H3.5" />
    </Svg>
  ),
  ZoomIn: (p: P) => (
    <Svg {...p}>
      <circle cx="7" cy="7" r="4.5" />
      <path d="M10.5 10.5l2.75 2.75M7 5v4M5 7h4" />
    </Svg>
  ),
  ZoomOut: (p: P) => (
    <Svg {...p}>
      <circle cx="7" cy="7" r="4.5" />
      <path d="M10.5 10.5l2.75 2.75M5 7h4" />
    </Svg>
  ),
  More: (p: P) => (
    <Svg {...p}>
      <circle cx="3.5" cy="8" r=".75" fill="currentColor" />
      <circle cx="8" cy="8" r=".75" fill="currentColor" />
      <circle cx="12.5" cy="8" r=".75" fill="currentColor" />
    </Svg>
  ),
  Pencil: (p: P) => (
    <Svg {...p}>
      <path d="M10.25 2.75 13.25 5.75 6 13H3v-3z" />
      <path d="m8.75 4.25 3 3" />
    </Svg>
  ),
  Trash: (p: P) => (
    <Svg {...p}>
      <path d="M2.75 4.25h10.5M6.25 4.25v-1.5h3.5v1.5" />
      <path d="m4 4.25.6 8.1a1 1 0 0 0 1 .9h4.8a1 1 0 0 0 1-.9l.6-8.1M6.75 7v3.75M9.25 7v3.75" />
    </Svg>
  ),
  Frame: (p: P) => (
    <Svg {...p}>
      <rect x="2.25" y="3" width="11.5" height="10" rx="2" />
      <path d="m2.75 11 3.5-3.5 2.75 2.75 1.5-1.5 2.75 2.75" />
      <circle cx="10.5" cy="6" r="1" />
    </Svg>
  ),
};
