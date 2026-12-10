import {
  ArrowDownRight, ArrowRight, ArrowUpRight, Bug, Calendar, Camera, ChartColumn, ChartLine, Check, ChevronDown, ChevronLeft,
  ChevronRight, ChevronsUpDown, CircleCheck, CircleX, Clock, CloudUpload, Copy, Download, Ellipsis, FileUp, Image, Info, List,
  ListFilter, LoaderCircle, LogOut, Minus, Pencil, Plus, ReceiptText, RefreshCw, ScanText, Search, Sparkles, Store, Tag, Trash2,
  TriangleAlert, User, X, type LucideIcon,
} from 'lucide-react'

const ICONS = {
  overview: ChartColumn, analyse: ChartLine, capture: Camera, receipts: ReceiptText, review: CircleCheck, products: Tag,
  left: ChevronLeft, right: ChevronRight, expand: ChevronDown, expandAll: ChevronsUpDown, close: X, up: ArrowUpRight,
  down: ArrowDownRight, arrow: ArrowRight, check: Check, alert: TriangleAlert, copy: Copy, spinner: LoaderCircle,
  file: FileUp, upload: CloudUpload, scan: ScanText, sparkles: Sparkles, tag: Tag, user: User, more: Ellipsis,
  trash: Trash2, refresh: RefreshCw, bug: Bug, calendar: Calendar, filter: ListFilter, download: Download, info: Info,
  plus: Plus, error: CircleX, search: Search, logout: LogOut, image: Image, list: List, edit: Pencil, clock: Clock,
  store: Store, minus: Minus,
} satisfies Record<string, LucideIcon>

export type IconName = keyof typeof ICONS

export function Icon({ name, className = 'size-4' }: { name: IconName; className?: string }) {
  const C = ICONS[name]
  return <C className={`${className} shrink-0${name === 'spinner' ? ' animate-spin' : ''}`} strokeWidth={1.8} aria-hidden />
}
