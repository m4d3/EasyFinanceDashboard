import { type ReactNode, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react"
import { createPortal } from "react-dom"
import { Check, Plus } from "lucide-react"
import { useT } from "@/i18n"

export interface PickerOption { value: string; label: string; color?: string; group?: string; hint?: string }

interface Props {
  options: PickerOption[]
  selected: string[]
  onSelect: (value: string) => void
  /** Renders the button that opens the list; spread `props` onto it. */
  trigger: (props: { onClick: (event: React.MouseEvent) => void; "aria-expanded": boolean; "aria-haspopup": "listbox" }) => ReactNode
  multiple?: boolean
  placeholder?: string
  /** Offer "Create …" for a typed value that matches no option (tags). */
  onCreate?: (text: string) => void
}

/** A searchable dropdown list, keyboard driven: type to filter, arrows to move, Enter to pick. */
export function Picker({ options, selected, onSelect, trigger, multiple, placeholder, onCreate }: Props) {
  const t = useT()
  const searchLabel = placeholder ?? t("components.picker.search")
  const [anchor, setAnchor] = useState<DOMRect | null>(null)
  const [text, setText] = useState("")
  const [active, setActive] = useState(0)
  const panel = useRef<HTMLDivElement>(null)
  const [position, setPosition] = useState({ left: 0, top: 0 })

  const visible = useMemo(() => {
    const needle = text.trim().toLowerCase()
    return needle ? options.filter(option => `${option.label} ${option.group ?? ""}`.toLowerCase().includes(needle)) : options
  }, [options, text])
  const creatable = onCreate && text.trim() && !options.some(option => option.label.toLowerCase() === text.trim().toLowerCase())
  const count = visible.length + (creatable ? 1 : 0)

  function close() {
    setAnchor(null)
    setText("")
    setActive(0)
  }

  function choose(index: number) {
    if (index === visible.length && creatable) onCreate!(text.trim())
    else if (visible[index]) onSelect(visible[index].value)
    else return
    if (multiple) setText("")
    else close()
  }

  useLayoutEffect(() => {
    if (!anchor || !panel.current) return
    const height = panel.current.offsetHeight
    const width = panel.current.offsetWidth
    const below = anchor.bottom + 4 + height <= window.innerHeight
    setPosition({
      left: Math.max(8, Math.min(anchor.left, window.innerWidth - width - 8)),
      top: below ? anchor.bottom + 4 : Math.max(8, anchor.top - height - 4),
    })
  }, [anchor, count])

  useEffect(() => {
    if (!anchor) return
    const outside = (event: MouseEvent) => { if (!panel.current?.contains(event.target as Node)) close() }
    const scroll = (event: Event) => { if (!panel.current?.contains(event.target as Node)) close() }
    document.addEventListener("mousedown", outside)
    window.addEventListener("scroll", scroll, true)
    return () => {
      document.removeEventListener("mousedown", outside)
      window.removeEventListener("scroll", scroll, true)
    }
  }, [anchor])

  let lastGroup: string | undefined
  return <>
    {trigger({
      onClick: event => {
        event.stopPropagation()
        if (anchor) close()
        else setAnchor((event.currentTarget as HTMLElement).getBoundingClientRect())
      },
      "aria-expanded": Boolean(anchor), "aria-haspopup": "listbox",
    })}
    {/* React bubbles events through portals to the trigger's ancestors; stop them here so a
        click or Enter in the list never also activates the table row that holds the trigger. */}
    {anchor && createPortal(<div ref={panel} className="popover" style={position}
      onClick={event => event.stopPropagation()} onKeyDown={event => event.stopPropagation()}>
      <input className="input" autoFocus value={text} placeholder={searchLabel} aria-label={searchLabel}
        onChange={event => { setText(event.target.value); setActive(0) }}
        onKeyDown={event => {
          if (event.key === "Escape") close()
          else if (event.key === "ArrowDown") { event.preventDefault(); setActive(index => Math.min(count - 1, index + 1)) }
          else if (event.key === "ArrowUp") { event.preventDefault(); setActive(index => Math.max(0, index - 1)) }
          else if (event.key === "Enter") { event.preventDefault(); choose(active) }
        }}/>
      <div className="popover-list" role="listbox" aria-multiselectable={multiple}>
        {visible.map((option, index) => {
          const header = option.group && option.group !== lastGroup ? option.group : null
          lastGroup = option.group
          const isSelected = selected.includes(option.value)
          return <div key={option.value}>
            {header && <div className="popover-group">{header}</div>}
            <button type="button" role="option" aria-selected={isSelected} className="option" data-active={index === active}
              onMouseEnter={() => setActive(index)} onClick={() => choose(index)}>
              {option.color && <i className="dot" style={{ background: option.color }}/>}
              <span>{option.label}</span>
              {option.hint && <span className="faint">{option.hint}</span>}
              {isSelected && <Check size={15} className="check-mark"/>}
            </button>
          </div>
        })}
        {creatable && <button type="button" className="option" data-active={active === visible.length} onClick={() => choose(visible.length)}>
          <Plus size={15}/><span>{t("components.picker.create", { text: text.trim() })}</span></button>}
        {!count && <div className="option faint">{t("components.picker.none")}</div>}
      </div>
    </div>, document.body)}
  </>
}
