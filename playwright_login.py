import time
from playwright.sync_api import sync_playwright


def login_ragflow():
    """使用 Playwright 自动登录 RAGFlow 并验证"""

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()

        try:
            print("正在访问 http://localhost:9223 ...")
            page.goto("http://localhost:9223/login", timeout=60000, wait_until="domcontentloaded")

            print("等待页面加载...")
            time.sleep(5)
            page.wait_for_load_state("networkidle", timeout=30000)

            # 登录表单操作
            login_form = page.locator("form").first

            email_input = login_form.locator("input[name='email']").first
            email_input.fill("zhangyiqing@huan.tv")
            print("已输入用户名")

            password_input = login_form.locator("input[name='password']").first
            password_input.fill("qr11170513")
            print("已输入密码")

            login_button = login_form.locator("button[type='submit']").first
            login_button.click()
            print("已点击登录按钮")

            # 等待登录完成
            time.sleep(5)
            page.wait_for_load_state("networkidle", timeout=30000)

            # 验证登录状态
            current_url = page.url
            page_content = page.locator("body").inner_text()

            print(f"\n当前 URL: {current_url}")

            # 判断是否登录成功
            if "欢迎来到RAGFlow" in page_content or "知识库" in page_content:
                print("✅ 登录成功！用户可以看到知识库列表")

                # 保存登录成功截图
                page.screenshot(path="/opt/ragflow-0.24.0/login_success.png", full_page=True)
                print("登录成功截图已保存到 login_success.png")

                # 尝试访问知识库页面验证
                page.goto("http://localhost:9223/knowledge", timeout=30000)
                time.sleep(3)
                page.screenshot(path="/opt/ragflow-0.24.0/knowledge_page.png", full_page=True)
                print("知识库页面截图已保存到 knowledge_page.png")

            else:
                print("❌ 登录失败")
                page.screenshot(path="/opt/ragflow-0.24.0/login_failed.png", full_page=True)

                # 检查错误信息
                try:
                    error = page.locator(".ant-message, .error").inner_text(timeout=3000)
                    print(f"错误信息: {error}")
                except:
                    pass

        except Exception as e:
            print(f"错误: {e}")
            page.screenshot(path="/opt/ragflow-0.24.0/error.png", full_page=True)

        finally:
            browser.close()


if __name__ == "__main__":
    login_ragflow()