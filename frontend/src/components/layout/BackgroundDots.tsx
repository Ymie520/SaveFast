/**
 * 页面底层装饰：极淡的紫色点阵纹理。
 *
 * 大面积深色容易显得空洞，铺一层点阵制造质感（见 docs/03-设计规范.md 第三节）。
 * 固定铺满视口、pointer-events-none、z-index 为负，不干扰任何交互。
 */

export function BackgroundDots() {
  return (
    <div
      className="bg-dot-grid pointer-events-none fixed inset-0 -z-10"
      aria-hidden="true"
    />
  )
}
