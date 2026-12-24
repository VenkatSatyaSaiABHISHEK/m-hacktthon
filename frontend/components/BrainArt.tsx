import Image from "next/image";

export function BrainArt() {
  return (
    <div aria-hidden="true" className="brain-art">
      <div className="orbit">
        <i />
        <i />
        <i />
      </div>
      <Image src="/brain.png" alt="" width={1448} height={1086} priority sizes="(min-width: 900px) 45vw, 90vw" />
    </div>
  );
}
