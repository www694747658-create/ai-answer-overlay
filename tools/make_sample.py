"""生成一张模拟学习通答题页面的测试图片（仅用于开发自测）。"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "runtime" / "sample_quiz.png"
FONT = "C:/Windows/Fonts/msyh.ttc"
FONT_BOLD = "C:/Windows/Fonts/msyhbd.ttc"


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_BOLD if bold else FONT, size)


def main() -> None:
    OUT.parent.mkdir(exist_ok=True)
    image = Image.new("RGB", (1536, 864), "#F5F7FA")
    draw = ImageDraw.Draw(image)

    # 浏览器/平台顶栏
    draw.rectangle((0, 0, 1536, 54), fill="#FFFFFF")
    draw.text((42, 14), "学习通", font=font(22, True), fill="#2B5AED")
    draw.text((1180, 18), "课程  /  章节测验", font=font(15), fill="#7A8299")
    draw.line((0, 54, 1536, 54), fill="#E3E7EF", width=1)

    # 左侧题号导航
    draw.rectangle((0, 54, 210, 864), fill="#FFFFFF")
    draw.text((36, 82), "答题卡", font=font(18, True), fill="#333A4D")
    for index in range(1, 6):
        x = 34 + ((index - 1) % 3) * 52
        y = 128 + ((index - 1) // 3) * 52
        draw.rectangle((x, y, x + 40, y + 40), outline="#D9DEE8", width=1, fill="#F8F9FC")
        draw.text((x + 12, y + 9), str(index), font=font(15), fill="#555D73")

    # 主内容
    draw.text((255, 92), "第 1 题  单选题", font=font(17, True), fill="#6B7280")
    draw.text((255, 130), "下列哪一项是辛亥革命的历史意义？", font=font(25, True), fill="#1F2430")
    options = [
        ("A.", "推翻了清王朝的统治，结束了两千多年的君主专制制度"),
        ("B.", "使中国完全沦为半殖民地半封建社会"),
        ("C.", "标志着新民主主义革命的开端"),
        ("D.", "建立了人民民主专政的国家政权"),
    ]
    y = 190
    for letter, text in options:
        draw.ellipse((258, y + 6, 282, y + 30), outline="#CBD2E0", width=2, fill="#FFFFFF")
        draw.text((261, y + 5), letter[0], font=font(14, True), fill="#5B647A")
        draw.text((298, y), text, font=font(21), fill="#2F3543")
        y += 58

    draw.line((255, 438, 1400, 438), fill="#E7EAF1", width=1)
    draw.text((255, 462), "第 2 题  多选题", font=font(17, True), fill="#6B7280")
    draw.text((255, 498), "下列哪些属于计算机的输入设备？", font=font(24, True), fill="#1F2430")
    y = 552
    for letter, text in [
        ("A.", "键盘"),
        ("B.", "鼠标"),
        ("C.", "显示器"),
        ("D.", "扫描仪"),
    ]:
        draw.ellipse((258, y + 5, 280, y + 27), outline="#CBD2E0", width=2, fill="#FFFFFF")
        draw.text((261, y + 3), letter[0], font=font(13, True), fill="#5B647A")
        draw.text((296, y - 1), text, font=font(20), fill="#2F3543")
        y += 48

    draw.rectangle((255, 760, 1400, 820), fill="#FFFFFF", outline="#E1E5EE")
    draw.text((272, 776), "第 3 题  判断题：TCP 协议是一种面向连接的传输层协议。", font=font(18), fill="#2F3543")
    draw.text((1120, 776), "A. 正确    B. 错误", font=font(17), fill="#555D73")

    image.save(OUT)
    print(OUT)


if __name__ == "__main__":
    main()
