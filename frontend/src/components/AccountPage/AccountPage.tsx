import DeleteAccount from "../DeleteAccount/DeleteAccount"
import ShortcutKey from "../ShortcutKey/ShortcutKey"
import ShortcutSetup from "../ShortcutSetup/ShortcutSetup"
import Notifications from "../Notifications/Notifications"
import styles from "./AccountPage.module.css"

type Props = {
  user: string
  onUnauthorized: () => void
  showToast: (message: string) => void
  onSignOut: () => void
  onDeleted: () => void
}

export default function AccountPage({
  user,
  onUnauthorized,
  showToast,
  onSignOut,
  onDeleted,
}: Props) {
  return (
    <section>
      <h2 className="section-title">Shortcut key</h2>
      <ShortcutKey onUnauthorized={onUnauthorized} showToast={showToast} />

      <h2 className="section-title">Alarm Shortcut</h2>
      <ShortcutSetup />

      <h2 className="section-title">Notifications</h2>
      <Notifications onUnauthorized={onUnauthorized} showToast={showToast} />

      <h2 className="section-title">Privacy</h2>
      <div className={`card ${styles.privacy}`}>
        <p>
          Other people using the app can't see your trips or your week. They're
          saved on this app's server, and the person who runs it can see
          everything saved there.
        </p>
      </div>

      <DeleteAccount
        onUnauthorized={onUnauthorized}
        onDeleted={onDeleted}
        showToast={showToast}
      />

      <p className="footnote">Signed in as {user}</p>
      <button className="link" onClick={onSignOut}>
        Sign out
      </button>
    </section>
  )
}
