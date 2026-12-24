import { Link, useRouter } from "@tanstack/react-router";
import type { MouseEvent, ReactElement, ReactNode } from "react";
import { BackIcon } from "./icons";
import { useDeclareTitle } from "./title";

type ButtonAction =
  /** What pressing it does. */
  | { onPress: () => void; to?: never; href?: never; submit?: never }
  /** Where in the app it leads. A real link, so a middle click opens a new tab. */
  | { to: string; onPress?: never; href?: never; submit?: never }
  /** An address outside the app, or one the back-end answers, such as `/auth/login`. */
  | { href: string; onPress?: never; to?: never; submit?: never }
  /** Sends the form it is in. */
  | { submit: true; onPress?: never; to?: never; href?: never };

export type ButtonProps = ButtonAction & {
  label: string;
  /** Primary for what the page is for, secondary for something done now and then, plain for a way back. */
  variant?: "primary" | "secondary" | "plain";
  disabled?: boolean;
  icon?: ReactNode;
};

/** A labelled action as a pill. */
export function Button(props: ButtonProps): ReactElement {
  const variant = props.variant ?? "primary";
  const className = variant === "primary" ? "button" : `button button-${variant}`;
  const content = (
    <>
      {props.icon}
      {props.label}
    </>
  );
  if (props.to !== undefined)
    return (
      <Link className={className} to={props.to}>
        {content}
      </Link>
    );
  if (props.href !== undefined)
    return (
      <a className={className} href={props.href}>
        {content}
      </a>
    );
  return (
    <button
      className={className}
      type={props.submit ? "submit" : "button"}
      disabled={props.disabled}
      onClick={props.onPress}
    >
      {content}
    </button>
  );
}

/** The page's heading: a way back over the title when the page is a step below another. It also names the
 * page for the top bar and the browser tab. */
export function PageHeading({
  title,
  back,
  children,
}: {
  title: string;
  back?: { label: string; to: string };
  /** What sits at the end of the title row, such as a button. */
  children?: ReactNode;
}): ReactElement {
  useDeclareTitle(title);
  const router = useRouter();
  // Back to a page one came from is a step back, so that its place is kept and the browser's back button does
  // not lead here again. Otherwise, such as from a shared address, the link opens the page.
  const stepBack = (event: MouseEvent) => {
    const newTab = event.metaKey || event.ctrlKey || event.shiftKey || event.altKey;
    if (newTab || router.options.context.previousPath() !== back?.to) return;
    event.preventDefault();
    router.history.back();
  };
  return (
    <div className="pageheading">
      {back && (
        <Link className="eyebrow" to={back.to} onClick={stepBack}>
          <BackIcon size={15} strokeWidth={2.3} />
          {back.label}
        </Link>
      )}
      <div className="pageheading-row">
        <h1>{title}</h1>
        {children}
      </div>
    </div>
  );
}

/** A whole page: its heading, then its blocks of content as one column, a section's step apart. */
export function Page({
  title,
  back,
  children,
}: {
  title: string;
  back?: { label: string; to: string };
  children: ReactNode;
}): ReactElement {
  return (
    <>
      <PageHeading title={title} back={back} />
      <div className="content">{children}</div>
    </>
  );
}

/** A white sheet raised off the paper, with an optional heading above it. */
export function Card({
  title,
  aside,
  children,
}: {
  title?: string;
  /** A quiet line at the end of the heading row, such as a count. */
  aside?: ReactNode;
  children: ReactNode;
}): ReactElement {
  if (title === undefined) return <div className="card">{children}</div>;
  return (
    <section className="card-section">
      <div className="card-heading">
        <h2 className="card-title">{title}</h2>
        {aside !== undefined && <span className="card-aside">{aside}</span>}
      </div>
      <div className="card">{children}</div>
    </section>
  );
}

/** A list row: a tile, the text, and an optional value at the end. Inside a card it reaches the card's
 * edges. A row that leads somewhere or does something ends in a chevron. */
export function Row({
  leading,
  trailing,
  to,
  onPress,
  disabled,
  children,
}: {
  leading?: ReactNode;
  trailing?: ReactNode;
  to?: string;
  onPress?: () => void;
  disabled?: boolean;
  /** The text: a strong line, then quieter ones under it. */
  children: ReactNode;
}): ReactElement {
  const chevron = (to !== undefined || onPress !== undefined) && (
    <span className="row-chevron">
      <BackIcon size={16} strokeWidth={2.1} />
    </span>
  );
  const content = (
    <>
      {leading ?? <span />}
      <span className="row-text">{children}</span>
      <span className="row-end">
        {trailing}
        {chevron}
      </span>
    </>
  );
  if (to !== undefined)
    return (
      <Link className="row" to={to}>
        {content}
      </Link>
    );
  if (onPress !== undefined)
    return (
      <button type="button" className="row" onClick={onPress} disabled={disabled}>
        {content}
      </button>
    );
  return <div className="row">{content}</div>;
}

/** One fact lifted out of a card, on a washed plate. */
export function Callout({
  icon,
  title,
  children,
}: {
  icon: ReactElement;
  title: string;
  children: ReactNode;
}): ReactElement {
  return (
    <div className="callout">
      <span className="callout-tile">{icon}</span>
      <span className="callout-text">
        <small>{title}</small>
        <strong>{children}</strong>
      </span>
    </div>
  );
}

/** Something the reader should know before going on. Caution for what needs attention. */
export function Notice({
  tone = "info",
  alert,
  children,
}: {
  tone?: "info" | "caution" | "danger";
  /** Read out at once by a screen reader, for what has just gone wrong. */
  alert?: boolean;
  children: ReactNode;
}): ReactElement {
  return (
    <div className={`notice notice-${tone}`} role={alert ? "alert" : undefined}>
      {children}
    </div>
  );
}

/** A short fact about a row, such as "Har inte svarat". */
export const Tag = ({ tone, children }: { tone: "caution" | "positive"; children: ReactNode }) => (
  <span className={`tag tag-${tone}`}>{children}</span>
);

/** The first letters of the first and last names, as the tile in front of a name. */
export function Initials({ name }: { name: string }): ReactElement {
  const words = name.trim().split(/\s+/u);
  const first = words.at(0)?.at(0) ?? "";
  const last = words.length > 1 ? (words.at(-1)?.at(0) ?? "") : "";
  return (
    <span aria-hidden="true" className="initials">
      {`${first}${last}`.toLocaleUpperCase("sv")}
    </span>
  );
}
