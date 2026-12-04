// خلفية لوحات التحكم: أزرق داكن سادة مع ضوء خفيف من الزاوية العليا اليسرى (ألوان الـ palette).
export default function AppBackground() {
  return (
    <>
      <div className="fixed inset-0 bg-navy-900" />
      <div className="pointer-events-none fixed inset-0 bg-[radial-gradient(60%_50%_at_0%_0%,rgba(152,169,196,0.22),transparent_70%)]" />
    </>
  )
}
