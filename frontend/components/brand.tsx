import Image from "next/image"

export function Wordmark({ dark = false }: { dark?: boolean }) {
  return (
    <Image
      className="wordmark"
      src={dark ? "/brand/wordmark-dark.svg" : "/brand/wordmark-light.svg"}
      width={152}
      height={40}
      alt="9anounji"
    />
  )
}
export function Mascot({ size = 40 }: { size?: number }) {
  return (
    <Image
      className="mascot"
      src="/brand/mascot.svg"
      width={size}
      height={size}
      alt=""
      aria-hidden="true"
    />
  )
}
