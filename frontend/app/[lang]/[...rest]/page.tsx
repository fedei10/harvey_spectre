import { notFound } from "next/navigation"

// The root layout lives under [lang], so unmatched paths need this to reach not-found.tsx.
export default function CatchAll() {
  notFound()
}
