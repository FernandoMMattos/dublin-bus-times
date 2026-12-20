import type { Page } from "../../hooks/usePage/usePage"
import styles from "./PageTabs.module.css"

const TABS: { page: Page; label: string }[] = [
  { page: "week", label: "Week" },
  { page: "trips", label: "Trips" },
  { page: "account", label: "Account" },
]

type Props = {
  current: Page
}

export default function PageTabs({ current }: Props) {
  return (
    <nav className={styles.tabs} aria-label="Pages">
      {TABS.map(({ page, label }) => (
        <a
          key={page}
          href={`#${page}`}
          aria-current={page === current ? "page" : undefined}
        >
          {label}
        </a>
      ))}
    </nav>
  )
}
