import styles from "./ShortcutSetup.module.css"

// The shared Shortcut. This copy has no key in it: it asks for one when it's added.

const SHORTCUT =
  "https://www.icloud.com/shortcuts/067b7fc75c84495ab210a9092882630a"

export default function ShortcutSetup() {
  return (
    <div className={`card ${styles.card}`}>
      <ol className={styles.steps}>
        <li>
          Make a key above and copy it. Add the Shortcut, paste the key when it
          asks, then rename it to <strong>Bus alarm</strong>.
          <a className={`primary ${styles.add}`} href={SHORTCUT}>
            Add the Bus alarm Shortcut
          </a>
        </li>
        <li>
          In Shortcuts, open <strong>Automation</strong>, tap <strong>+</strong>{" "}
          and choose <strong>Time of Day</strong>. Pick a morning time at least
          30 minutes before you leave, like 05:30, with <strong>Daily</strong>{" "}
          and <strong>Run Immediately</strong>. Choose{" "}
          <strong>Bus alarm</strong>, then add an afternoon time for evening
          shifts, like 12:30. Keep the first before 12:00 and the second after:
          you get one notification a day, from the run that matches your shift.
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
        asleep. Keep the name Bus alarm: tapping a warning runs the Shortcut
        with that name.
      </p>
    </div>
  )
}
