/**
 * 前端时间引用工具的离线回归测试。
 *
 * 用与后端 `scripts/qa_mindmap_test.py` 完全相同的用例，保证前端
 * `normalizeCitations` / `buildTimestampUrl` 与后端口径一致。
 *
 * 运行：node --experimental-strip-types frontend/scripts/timestamp_test.mjs
 */

import {
  buildTimestampUrl,
  normalizeCitations,
  splitCitations,
  supportsTimestampJump,
  formatStamp,
} from '../src/lib/timestamp.ts'

let checks = 0
const failures = []

function check(condition, label) {
  checks += 1
  if (!condition) {
    failures.push(label)
    console.log(`  [失败] ${label}`)
  } else {
    console.log(`  [通过] ${label}`)
  }
}

function eq(actual, expected, label) {
  check(actual === expected, actual === expected ? label : `${label}（期望 ${JSON.stringify(expected)}，实际 ${JSON.stringify(actual)}）`)
}

console.log('一、引用规整（与后端 qa_mindmap_test.py 同一批用例）')
const segments = [
  { start: 0, end: 5 },
  { start: 5, end: 12 },
  { start: 12, end: 20 },
]
eq(normalizeCitations('见 [0:07] 处', segments), '见 [00:05] 处', '段中间的引用吸附到该段起点')
eq(normalizeCitations('见【0:13】处', segments), '见[00:12]处', '全角方括号也能识别')
eq(normalizeCitations('见 [00:00:13] 处', segments), '见 [00:12] 处', 'hh:mm:ss 归一为 mm:ss')
eq(normalizeCitations('见 [99:59] 处', segments), '见 处', '超出视频时长的引用被删除且不留多余空格')
eq(normalizeCitations('没有任何引用', segments), '没有任何引用', '没有引用时原样返回')
eq(normalizeCitations('见 [0:07] 处', []), '见 [0:07] 处', '没有字幕时不改动文本')
eq(normalizeCitations('见 [00:07-00:13] 内', segments), '见 [00:05]-[00:12] 内', '区间拆成两个时间点')
eq(normalizeCitations('见 [00:07至00:13]', segments), '见 [00:05]-[00:12]', '中文「至」分隔的区间')
eq(normalizeCitations('见 [00:01, 00:15] 两处', segments), '见 [00:00]、[00:12] 两处', '多点引用拆成多个时间点')
eq(normalizeCitations('见 [00:06-00:08]', segments), '见 [00:05]', '区间两端吸附到同一段只保留一个')
eq(normalizeCitations('在 00:13 处', segments), '在 [00:12] 处', '不带括号的时间被规整')
eq(normalizeCitations('下午 3:30 开会', segments), '下午 3:30 开会', '不在字幕段内的普通钟点保持原样')
eq(normalizeCitations('见 [00:13] 和 [88:00] 处', segments), '见 [00:12] 和 处', '混合时只删越界的那个')
eq(normalizeCitations('**[99:59]** 很重要', segments), '很重要', '删除后不留空的粗体标记')
eq(normalizeCitations('见 [12:75] 处', segments), '见 [12:75] 处', '秒数不合法的写法不当作引用')

const far = [
  { start: 0, end: 10 },
  { start: 100, end: 110 },
]
eq(normalizeCitations('见 [00:20]', far), '见 [00:00]', '离最近段 10 秒（容差内）吸附')
eq(normalizeCitations('见 [00:26]', far), '见', '超过 15 秒（容差外）删除')
eq(normalizeCitations('见 [00:25]', far), '见 [00:00]', '恰好 15 秒（边界）保留')
eq(normalizeCitations('见 [01:40] 和 [00:50]', far), '见 [01:40] 和', '同句里容差内保留、容差外删除')

console.log('\n二、流式半截引用只识别闭合的')
const half = splitCitations('作者在 [03:1')
check(half.length === 1 && half[0].seconds === null, '未闭合的 [03:1 保持为普通文字')
const closed = splitCitations('作者在 [03:12] 提到')
check(closed.length === 3 && closed[1].seconds === 192, '闭合后识别为 192 秒的引用')
check(splitCitations('[00:01:05]')[0].seconds === 65, 'hh:mm:ss 引用换算正确')

console.log('\n三、跳转链接（与后端 timestamp_links 同口径）')
eq(buildTimestampUrl('https://www.youtube.com/watch?v=abc', 75), 'https://www.youtube.com/watch?v=abc&t=75s', 'YouTube 追加 t=75s')
eq(buildTimestampUrl('https://youtu.be/abc', 5), 'https://youtu.be/abc?t=5s', 'youtu.be 短链')
eq(buildTimestampUrl('https://www.bilibili.com/video/BV1xx?p=2', 90), 'https://www.bilibili.com/video/BV1xx?p=2&t=90', 'B站保留分 P')
eq(buildTimestampUrl('https://www.youtube.com/watch?v=abc&t=10s', 75), 'https://www.youtube.com/watch?v=abc&t=75s', '已有 t 参数被覆盖')
eq(buildTimestampUrl('https://www.douyin.com/video/1', 5), null, '抖音不支持定位')
eq(buildTimestampUrl('https://fakeyoutube.com/watch?v=1', 5), null, '仿冒域名不被误判')
eq(buildTimestampUrl('https://youtube.com.evil.cn/x', 5), null, '域名后缀欺骗不被误判')
eq(buildTimestampUrl('https://notbilibili.com/x', 5), null, 'notbilibili.com 不被误判')
check(buildTimestampUrl('https://m.youtube.com/watch?v=1', 5) !== null, '子域名正常识别')
eq(buildTimestampUrl('not a url', 5), null, '非法地址返回 null')
eq(buildTimestampUrl('javascript:alert(1)', 5), null, '非 http(s) 协议返回 null')
eq(buildTimestampUrl('https://youtu.be/abc', -3), 'https://youtu.be/abc?t=0s', '负数秒夹到 0')
check(supportsTimestampJump('https://www.youtube.com/watch?v=1') === true, 'YouTube 支持跳转')
check(supportsTimestampJump('https://www.douyin.com/video/1') === false, '抖音不支持跳转')
eq(formatStamp(3900), '1:05:00', '超过一小时用 h:mm:ss')

console.log(`\n共 ${checks} 项检查，失败 ${failures.length} 项`)
if (failures.length > 0) {
  process.exit(1)
}
console.log('全部通过')
