export default function Logo({ size = 36 }) {
  return (
    <span className="inline-flex items-center gap-2">
      <img src="/logo.svg" width={size} height={size} alt="" />
      <span className="text-lg font-extrabold tracking-wide">
        XPERT <span className="text-brand">CAPITAL</span>
      </span>
    </span>
  )
}
