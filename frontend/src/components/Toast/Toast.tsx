import styles from "./Toast.module.css"

type Props = {
  message: string
  visible: boolean
}

export default function Toast({ message, visible }: Props) {
  return (
    <div
      className={`${styles.toast} ${visible ? styles.visible : ""}`}
      role="status"
    >
      {message}
    </div>
  )
}
