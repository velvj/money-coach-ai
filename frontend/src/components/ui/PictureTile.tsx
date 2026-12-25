const sizes = {
  bar: { tile: 'size-12 rounded-control', image: 'size-11' },
  page: { tile: 'size-[120px] rounded-card desktop:size-[200px]', image: 'size-full' },
}

/** One 3D picture on its navy tile (owner's choice: a still picture, one per screen, decorative). */
export function PictureTile({ src, size }: { src: string; size: keyof typeof sizes }) {
  const { tile, image } = sizes[size]
  return (
    <div className={`flex shrink-0 items-center justify-center overflow-hidden bg-navy-dark ${tile}`}>
      <img alt="" src={src} width={512} height={512} className={`picture-fade object-cover ${image}`} />
    </div>
  )
}
