import styles from "./ShortcutSetup.module.css"

// The shared Shortcut. This copy has no key in it: it asks for one when it's added.

const SHORTCUT =
  "https://www.icloud.com/shortcuts/19c5f84079fa448e89468552b5fbc0c7"

export default function ShortcutSetup() {
  return (
    <div className={`card ${styles.card}`}>
      <ol className={styles.steps}>
        <li>
          Make a key above and copy it. Add the Shortcut, and paste the key when
          it asks.
          <a className={`primary ${styles.add}`} href={SHORTCUT}>
            Add the Bus alarm Shortcut
          </a>
        </li>
        <li>
          In Shortcuts, open <strong>Automation</strong>, tap <strong>+</strong>{" "}
          and choose <strong>Time of Day</strong>. Pick a time well before you
          leave, like 05:30, with <strong>Daily</strong> and{" "}
          <strong>Run Immediately</strong>. Choose <strong>Bus alarm</strong>,
          then add a time for the other shift, like 12:30.
        </li>
        <li>
          In Settings, go to <strong>Apps</strong>, <strong>Shortcuts</strong>,{" "}
          <strong>Advanced</strong> and turn on{" "}
          <strong>Allow Deleting Without Confirmation</strong>.
        </li>
        <li>
          Run <strong>Bus alarm</strong> once and tap{" "}
          <strong>Always Allow</strong> each time it asks.
        </li>
      </ol>
      <p className={`hint ${styles.note}`}>
        Steps 3 and 4 stop your phone asking questions at 05:30, while you're
        asleep. Keep the name Bus alarm: tapping a delay warning runs the
        Shortcut with that name.
      </p>
    </div>
  )
}
