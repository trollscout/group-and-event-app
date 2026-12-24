import type { ReactElement, ReactNode } from "react";

export type IconProps = {
  /** The edge length in pixels. Left out, the icon fills the box it is drawn in. */
  size?: number;
  strokeWidth?: number;
};

/** The frame every icon draws in: a 24-point box, colored by the text around it. Hidden from assistive
 * technology, because an icon always sits beside words that say the same. */
function stroke(children: ReactNode, { size, strokeWidth = 2 }: IconProps): ReactElement {
  return (
    <svg
      viewBox="0 0 24 24"
      width={size}
      height={size}
      fill="none"
      stroke="currentColor"
      strokeWidth={strokeWidth}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {children}
    </svg>
  );
}

export const BackIcon = (props: IconProps) => stroke(<path d="M14.4 5.6 8 12l6.4 6.4" />, props);

export const HealthIcon = (props: IconProps) =>
  stroke(
    <>
      <path d="M12 20s-7.5-4.6-8.6-9.6A4.6 4.6 0 0 1 12 6.6a4.6 4.6 0 0 1 8.6 3.8C19.5 15.4 12 20 12 20z" />
      <path d="M5.5 12.5h3.2l1.6-2.6 2.4 4.4 1.6-1.8h4.2" />
    </>,
    props,
  );

export const HomeIcon = (props: IconProps) =>
  stroke(
    <>
      <path d="M3.2 11.2 12 4.2l8.8 7" />
      <path d="M5.6 10.2v9.6h12.8v-9.6" />
      <path d="M10.4 19.8v-5.2h3.2v5.2" />
    </>,
    props,
  );

export const MailIcon = (props: IconProps) =>
  stroke(
    <>
      <rect x="3" y="5" width="18" height="14" rx="2" />
      <path d="m3.5 7 8.5 6.5L20.5 7" />
    </>,
    props,
  );

/** Three dots, for what there was no room to show. */
export const MoreIcon = (props: IconProps) =>
  stroke(
    [5.2, 12, 18.8].map((cx) => (
      <circle key={cx} cx={cx} cy="12" r="1.8" fill="currentColor" stroke="none" />
    )),
    props,
  );

export const ParticipantsIcon = (props: IconProps) =>
  stroke(
    <>
      <path d="M9 4.6a3.4 3.4 0 1 1 0 6.8 3.4 3.4 0 0 1 0-6.8" />
      <path d="M2.8 20c0-3.5 2.8-5.8 6.2-5.8s6.2 2.3 6.2 5.8" />
      <path d="M16.4 5.4a3.4 3.4 0 0 1 0 6.6" />
      <path d="M17.6 14.6c2.3.6 3.8 2.5 3.8 5.4" />
    </>,
    props,
  );

export const PersonIcon = (props: IconProps) =>
  stroke(
    <>
      <circle cx="12" cy="8" r="4" />
      <path d="M4.5 20.5a7.5 7.5 0 0 1 15 0" />
    </>,
    props,
  );

export const SearchIcon = (props: IconProps) =>
  stroke(
    <>
      <circle cx="11" cy="11" r="7" />
      <path d="m16.5 16.5 4 4" />
    </>,
    props,
  );
