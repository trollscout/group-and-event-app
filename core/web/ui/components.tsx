import { Link, useRouter } from "@tanstack/react-router";
import {
  type ComponentProps,
  type KeyboardEvent,
  type MouseEvent,
  type ReactElement,
  type ReactNode,
  useId,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import { ApiError } from "../backend/client";
import { BackIcon, SearchIcon } from "./icons";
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
 * edges. A row that leads somewhere, does something or folds out ends in a chevron. */
export function Row({
  leading,
  trailing,
  to,
  onPress,
  disabled,
  details,
  open,
  children,
}: {
  leading?: ReactNode;
  trailing?: ReactNode;
  to?: string;
  onPress?: () => void;
  disabled?: boolean;
  /** What a press folds out under the row. */
  details?: ReactNode;
  /** Whether it is folded out to begin with. A change folds every such row out or in, as from one button for
   * a whole list. */
  open?: boolean;
  /** The text: a strong line, then quieter ones under it. */
  children: ReactNode;
}): ReactElement {
  const chevron = (to !== undefined || onPress !== undefined || details !== undefined) && (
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
  if (details !== undefined)
    return (
      <details className="fold" open={open}>
        <summary className="row">{content}</summary>
        <div className="fold-details">{details}</div>
      </details>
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

/** Tabs on one track, with what the chosen one shows below. For a few parts of the same thing, one seen at a
 * time. */
export function Tabs({
  label,
  tabs,
  current,
  onChoose,
  children,
}: {
  /** What the parts are parts of, for a screen reader. */
  label: string;
  /** `mark` is a word that calls for attention, such as "Rätta". */
  tabs: { id: string; label: string; mark?: string }[];
  /** The id of the chosen tab. */
  current: string;
  onChoose: (id: string) => void;
  children: ReactNode;
}): ReactElement {
  const id = useId();
  const track = useRef<HTMLDivElement>(null);
  // Where the track is wider than the screen, the chosen tab goes to its middle, so its neighbours show too.
  // biome-ignore lint/correctness/useExhaustiveDependencies: each time another is chosen.
  useLayoutEffect(() => {
    const chosen = track.current?.querySelector<HTMLElement>("[aria-selected=true]");
    if (track.current && chosen)
      track.current.scrollLeft = chosen.offsetLeft - (track.current.clientWidth - chosen.offsetWidth) / 2;
  }, [current]);
  // Arrow keys move between the tabs, as in every other tab list.
  const move = (event: KeyboardEvent) => {
    const at = tabs.findIndex((tab) => tab.id === current);
    const to = { ArrowRight: at + 1, ArrowLeft: at - 1, Home: 0, End: -1 }[event.key];
    const next = to === undefined ? undefined : tabs.at(to % tabs.length);
    if (!next) return;
    event.preventDefault();
    onChoose(next.id);
    document.getElementById(`${id}-${next.id}`)?.focus();
  };
  return (
    <div className="tabs">
      <div className="tabs-track" role="tablist" aria-label={label} onKeyDown={move} ref={track}>
        {tabs.map((tab) => (
          <button
            key={tab.id}
            type="button"
            role="tab"
            id={`${id}-${tab.id}`}
            aria-selected={tab.id === current}
            aria-controls={tab.id === current ? `${id}-panel` : undefined}
            tabIndex={tab.id === current ? 0 : -1}
            onClick={() => onChoose(tab.id)}
          >
            {/* The stylesheet keeps room for the label in bold, so choosing a tab never moves the others. */}
            <span className="tabs-label" data-label={tab.label}>
              {tab.label}
            </span>
            {tab.mark && <span className="tabs-mark">{tab.mark}</span>}
          </button>
        ))}
      </div>
      <div role="tabpanel" id={`${id}-panel`} aria-labelledby={`${id}-${current}`}>
        {children}
      </div>
    </div>
  );
}

/** One thing to choose, as a row to press: a radio button for one of several, a checkbox for any of them or
 * for a yes on its own. Takes what an `<input>` takes. */
export function Choice({
  label,
  description,
  ...input
}: Omit<ComponentProps<"input">, "type"> & {
  type: "radio" | "checkbox";
  label: ReactNode;
  /** What choosing it means. */
  description?: string;
}): ReactElement {
  return (
    <label className="choice">
      <input {...input} />
      <span className="choice-text">
        <strong>{label}</strong>
        {description && <small>{description}</small>}
      </span>
    </label>
  );
}

/** A question answered with one or more `Choice`. */
export function ChoiceGroup({
  legend,
  notes,
  sideBySide,
  children,
  ...fieldset
}: ComponentProps<"fieldset"> & {
  /** The question. */
  legend: ReactNode;
  /** Shown between the question and the choices, such as a hint. */
  notes?: ReactNode;
  /** For two or three short choices, such as yes and no. */
  sideBySide?: boolean;
}): ReactElement {
  return (
    <fieldset {...fieldset}>
      <legend>{legend}</legend>
      {notes}
      <div className={sideBySide ? "choices choices-row" : "choices"}>{children}</div>
    </fieldset>
  );
}

/** Asks before something that cannot be undone. It is open while it is drawn, so draw it when the question is
 * asked and take it away on either answer. Escape and a press beside it are a no. */
export function ConfirmDialog({
  title,
  description,
  confirmLabel,
  onCancel,
  onConfirm,
}: {
  /** The question. */
  title: string;
  /** What a yes leads to. */
  description: string;
  /** What a yes does, such as "Ta bort lägret", rather than "Ja". */
  confirmLabel: string;
  onCancel: () => void;
  onConfirm: () => void;
}): ReactElement {
  const id = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  // A modal keeps the focus inside it. Closed before it is taken away, the browser gives the focus back to
  // what opened it.
  useLayoutEffect(() => {
    const element = dialog.current;
    element?.showModal();
    return () => element?.close();
  }, []);
  return (
    // biome-ignore lint/a11y/useKeyWithClickEvents: the press beside it is a shortcut, and Escape is the key for it.
    <dialog
      ref={dialog}
      className="confirm-dialog"
      aria-labelledby={`${id}-title`}
      aria-describedby={`${id}-description`}
      onCancel={onCancel}
      // The dialog itself is only hit beside its content.
      onClick={(event) => event.target === event.currentTarget && onCancel()}
    >
      <div className="confirm-dialog-body">
        <h2 id={`${id}-title`}>{title}</h2>
        <p id={`${id}-description`}>{description}</p>
        <div className="actions">
          {/* First, because the focus starts there and a stray Enter should change nothing. */}
          <Button variant="plain" label="Avbryt" onPress={onCancel} />
          <Button label={confirmLabel} onPress={onConfirm} />
        </div>
      </div>
    </dialog>
  );
}

/** What a query fetched, or that it is on its way, or that it failed with a way to try again. For every page
 * that shows something from the back-end:
 * `<Loaded query={lists} failed="Listorna gick inte att hämta.">{(lists) => …}</Loaded>` */
export function Loaded<T>({
  query,
  failed,
  children,
}: {
  /** What `useQuery` gave. */
  query: { data: T | undefined; error: Error | null; isFetching: boolean; refetch: () => unknown };
  /** What could not be fetched, in a sentence. A function can say more, from the back-end's reason. */
  failed: ReactNode | ((error: Error) => ReactNode);
  children: (data: T) => ReactNode;
}): ReactNode {
  const { data, error, isFetching, refetch } = query;
  // What was fetched before stays when the connection fails, but not once the back-end has said no: a former
  // leader should not go on reading. That holds until it says yes again, whatever else fails in between.
  const [refused, setRefused] = useState(false);
  const refusedNow = error instanceof ApiError && error.status < 500;
  if (refusedNow && !refused) setRefused(true);
  if (!error && refused) setRefused(false);
  const shown = data !== undefined && !refusedNow && !(refused && error) ? { data } : undefined;
  if (!error && !shown)
    return (
      <p role="status" className="waiting">
        Hämtar…
      </p>
    );
  return (
    <>
      {error && (
        <Notice tone={shown ? "caution" : "danger"} alert>
          <div>{typeof failed === "function" ? failed(error) : failed}</div>
          {shown && <p>Det som visas hämtades tidigare.</p>}
          {!refusedNow && (
            <div className="actions">
              <Button
                variant="secondary"
                label="Försök igen"
                disabled={isFetching}
                onPress={() => refetch()}
              />
            </div>
          )}
        </Notice>
      )}
      {shown && children(shown.data)}
    </>
  );
}

/** Says that there is nothing here, where a list would have been. */
export const Empty = ({ children }: { children: ReactNode }) => <p className="card empty">{children}</p>;

/** A field to search what is already on the page. */
export function SearchField({
  label,
  value,
  onChange,
}: {
  /** What one can search for, such as "Sök på namn". */
  label: string;
  value: string;
  onChange: (value: string) => void;
}): ReactElement {
  return (
    // The whole field is the label, so a press on the glass puts the cursor in it too.
    <label className="search">
      <SearchIcon size={18} />
      <input
        type="search"
        aria-label={label}
        placeholder={label}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        // Names, which a keyboard would only correct wrongly.
        autoComplete="off"
        autoCorrect="off"
        spellCheck={false}
      />
    </label>
  );
}

/** With fewer than these one finds the right one faster by looking. */
const WORTH_SEARCHING = 10;

/** A list one can search once it is long. Draw the list from what `children` is given. */
export function SearchList<T>({
  label,
  items,
  textOf,
  children,
}: {
  /** What one can search for, such as "Sök på namn". */
  label: string;
  items: T[];
  /** The text to search in one item. Every word written must be in it. */
  textOf: (item: T) => string;
  children: (found: T[]) => ReactNode;
}): ReactElement {
  const [search, setSearch] = useState("");
  if (items.length < WORTH_SEARCHING) return <>{children(items)}</>;
  const words = search.toLocaleLowerCase("sv").split(/\s+/u);
  const found = items.filter((item) => {
    const text = textOf(item).toLocaleLowerCase("sv");
    return words.every((word) => text.includes(word));
  });
  return (
    <>
      <SearchField label={label} value={search} onChange={setSearch} />
      {found.length ? children(found) : <Empty>Inget matchar sökningen.</Empty>}
    </>
  );
}
