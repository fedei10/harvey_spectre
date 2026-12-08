import Link from "next/link"
import { ArrowUpRight, BookOpen, Files, Newspaper } from "lucide-react"
import { collections } from "@/lib/library"
import { route, type Language } from "@/lib/language"

const symbols = { jort: Newspaper, codes: BookOpen, decrets: Files }

export function CollectionGrid({ lang }: { lang: Language }) {
  return (
    <div className="collection-grid">
      {collections(lang).map((collection) => {
        const Icon = symbols[collection.id as keyof typeof symbols] ?? Files
        return (
          <Link
            key={collection.id}
            className={`collection ${collection.tone}`}
            href={route(lang, "bibliotheque") + "?type=" + collection.id}
          >
            <span className="collection-mark">
              <Icon size={24} strokeWidth={1.5} aria-hidden="true" />
            </span>
            <span className="kicker">{collection.tag}</span>
            <h3>{collection.title}</h3>
            <p>{collection.description}</p>
            <ArrowUpRight
              className="collection-arrow"
              size={17}
              aria-hidden="true"
            />
          </Link>
        )
      })}
    </div>
  )
}
