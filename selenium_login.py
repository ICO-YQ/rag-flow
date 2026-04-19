import time
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options


def login_ragflow():
    """使用 Selenium 自动登录 RAGFlow"""

    # 配置 Chrome 选项
    chrome_options = Options()
    # chrome_options.add_argument('--headless')  # 如果需要无头模式
    chrome_options.add_argument('--no-sandbox')
    chrome_options.add_argument('--disable-dev-shm-usage')

    # 启动浏览器
    driver = webdriver.Chrome(options=chrome_options)

    try:
        # 访问登录页面
        print("正在访问 http://localhost:9223 ...")
        driver.get("http://localhost:9223")

        # 等待页面加载
        wait = WebDriverWait(driver, 10)

        # 查找用户名输入框
        print("查找用户名输入框...")
        username_input = wait.until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "input[type='text'], input[name='email'], input[placeholder*='邮箱'], input[placeholder*='用户名']"))
        )
        username_input.send_keys("zhangyiqing@huan.tv")
        print("已输入用户名")

        # 查找密码输入框
        print("查找密码输入框...")
        password_input = driver.find_element(By.CSS_SELECTOR, "input[type='password']")
        password_input.send_keys("qr11170513")
        print("已输入密码")

        # 查找登录按钮
        print("查找登录按钮...")
        login_button = wait.until(
            EC.element_to_be_clickable((By.CSS_SELECTOR, "button[type='submit'], button.login, button[class*='login']"))
        )
        login_button.click()
        print("已点击登录按钮")

        # 等待登录完成
        time.sleep(5)

        # 检查是否登录成功
        print("检查登录状态...")
        current_url = driver.current_url
        print(f"当前页面: {current_url}")

        # 保存截图
        driver.save_screenshot("/opt/ragflow-0.24.0/login_result.png")
        print("截图已保存到 login_result.png")

        # 等待用户查看
        print("登录完成，浏览器将保持打开状态，请手动关闭...")
        time.sleep(30)

    except Exception as e:
        print(f"登录过程出错: {e}")
        driver.save_screenshot("/opt/ragflow-0.24.0/login_error.png")
        print("错误截图已保存")

    finally:
        driver.quit()


if __name__ == "__main__":
    login_ragflow()