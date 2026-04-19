import asyncio
import os
from browser_use import Agent
from browser_use.llm import ChatOpenAI


async def login_task():
    """使用 browser-use 自动登录本地服务（使用阿里云通义千问）"""

    # 配置阿里云通义千问模型（使用 browser-use 自带的 ChatOpenAI）
    llm = ChatOpenAI(
        model="qwen-plus",
        api_key=os.environ.get("DASHSCOPE_API_KEY"),
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
    )

    # 创建 Agent 并执行登录任务
    agent = Agent(
        task="""请帮我完成以下登录任务：
        1. 访问 http://localhost:9223
        2. 找到用户名/邮箱输入框，输入: zhangyiqing@huan.tv
        3. 找到密码输入框，输入: qr11170513
        4. 找到登录按钮并点击
        5. 确认登录成功
        """,
        llm=llm,
    )

    result = await agent.run()
    print(f"登录结果: {result}")
    return result


if __name__ == "__main__":
    # 检查环境变量
    if not os.environ.get("DASHSCOPE_API_KEY"):
        print("错误: 请设置 DASHSCOPE_API_KEY 环境变量")
        exit(1)

    asyncio.run(login_task())