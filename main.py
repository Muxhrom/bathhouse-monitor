import os
import time
import datetime
import requests
import google.generativeai as genai
from PIL import Image
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options

# ==============================================================================
# === 1.【请在这里填写您的配置信息】 ===
# ==============================================================================

# [!] 提醒：请务必替换成您【新生成的】Gemini API密钥！
GEMINI_API_KEY = "############"
NTFY_TOPIC = "bathroom_call"
NOTIFICATION_THRESHOLD = 5 # 此行现在不再影响逻辑，但可以保留
DRIVER_PATH = r"C:\Users\admin\Desktop\chrome\chromedriver-win64\chromedriver.exe"
BROWSER_PATH = r"C:\Users\admin\Desktop\chrome\chrome-win64\chrome.exe"
TARGET_URL = "https://docs.qq.com/doc/DVHVTSW9LT1RaWm9m"
USER_PROMPT = "这是一个表格，提取“淋浴头数”为29的那一行的相对于29那个格子的右边一个格子中的数据'，只要数字，不要任何多余的文字或解释，如果那一格子为空白则返回0。"
SCREENSHOT_PATH = "web_capture.png"

# ==============================================================================
# === 程序核心功能部分 ===
# ==============================================================================

def take_screenshot(driver_path, browser_path, url, save_path):
    """使用Selenium打开指定URL并截图保存"""
    print(f"--- 步骤 1: 正在启动浏览器并准备截图 ---")
    service = Service(executable_path=driver_path)
    options = Options()
    options.binary_location = browser_path
    options.add_argument('--headless')
    options.add_argument('--disable-gpu')
    options.add_argument('--window-size=1920,1080')
    driver = None
    try:
        driver = webdriver.Chrome(service=service, options=options)
        print(f"浏览器已在后台启动，正在访问: {url}")
        driver.get(url)
        time.sleep(5)
        driver.save_screenshot(save_path)
        print(f"截图成功！已保存至: {save_path}")
        return True
    except Exception as e:
        print(f"[错误] 网页截图失败: {e}")
        return False
    finally:
        if driver:
            driver.quit()
            print("浏览器已关闭。")

def analyze_image_with_gemini(api_key, image_path, prompt_text):
    """调用 Gemini API，发送图片和文字并获取返回结果"""
    print(f"--- 步骤 2: 正在调用 Gemini API 分析图片 {image_path} ---")
    try:
        genai.configure(api_key=api_key)
        model = genai.GenerativeModel('gemini-1.5-flash-latest')
        img = Image.open(image_path)
        response = model.generate_content([prompt_text, img])
        print("Gemini API 分析成功！")
        return response.text
    except Exception as e:
        print(f"[错误] 调用 Gemini API 时发生错误: {e}")
        return None

def send_ntfy_push(topic, title, message):
    """向指定的 ntfy 主题发送推送通知"""
    url = f"https://ntfy.sh/{topic}"
    print(f"正在向 ntfy 主题 '{topic}' 发送推送...")
    try:
        requests.post(
            url,
            data=message.encode('utf-8'),
            headers={"Title": title.encode('utf-8')}
        )
        print("ntfy 推送成功。")
    except Exception as e:
        print(f"发送 ntfy 推送失败: {e}")

def run_check_and_notify():
    """将单次执行的核心逻辑封装成一个函数"""
    print(f"\n{'='*25}")
    print(f"开始执行新一轮检查: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'='*25}")
    
    if not take_screenshot(DRIVER_PATH, BROWSER_PATH, TARGET_URL, SCREENSHOT_PATH):
        send_ntfy_push(NTFY_TOPIC, "脚本运行失败", "程序在截图阶段发生错误，请检查日志。")
        return
    
    analysis_result = analyze_image_with_gemini(GEMINI_API_KEY, SCREENSHOT_PATH, USER_PROMPT)
    
    if analysis_result:
        result_text = analysis_result.strip()
        print(f"\n--- Gemini 的分析结果: ---\n{result_text}\n--------------------------\n")

        try:
            current_number = int(result_text)
            print(f"解析到当前人数为: {current_number}")

            # ====================【代码修改点】====================
            # 1. 移除了 if current_number < NOTIFICATION_THRESHOLD 的判断
            # 2. 修改了通知的标题和消息内容
            # 现在，无论人数是多少，都会发送通知
            title = "当前排队人数"
            message = f"当前排队人数为 {current_number}人"
            print(f"准备发送通知: {message}")
            send_ntfy_push(NTFY_TOPIC, title, message)
            # ======================================================

        except ValueError:
            print(f"无法将Gemini的返回结果 '{result_text}' 转换为数字进行比较。")
            title = "脚本结果解析异常"
            message = f"无法将Gemini返回的结果 '{result_text}' 解析为数字，请检查。"
            send_ntfy_push(NTFY_TOPIC, title, message)
    else:
        print("\n未能从Gemini获取分析结果。")
        send_ntfy_push(NTFY_TOPIC, "脚本运行失败", "未能从Gemini获取分析结果，请检查API Key或程序日志。")


# --- 主程序入口，使用修正后的调度逻辑 ---
if __name__ == "__main__":
    # 定义调度参数
    target_minutes = [3, 18, 33, 48]
    start_time = datetime.time(19, 31)
    end_time = datetime.time(22, 31)

    # 1. 程序启动后，立即执行一次
    try:
        print("程序启动，立即执行第一次检查...")
        run_check_and_notify()
    except Exception as e:
        print(f"\n!!!!!! 首次运行时发生严重错误: {e} !!!!!!")
        send_ntfy_push(NTFY_TOPIC, "脚本严重错误", f"程序首次运行时发生崩溃: {e}")

    # 2. 进入无限循环，智能计算下一次运行时间
    while True:
        try:
            now = datetime.datetime.now()
            
            # --- 新的、更可靠的下一个运行时间点计算方法 ---
            
            # 1. 生成今天所有可能的、尚未到来的运行时间点
            possible_runs_today = []
            for hour in range(now.hour, end_time.hour + 1):
                for minute in target_minutes:
                    potential_run_dt = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
                    if start_time <= potential_run_dt.time() <= end_time and potential_run_dt > now:
                        possible_runs_today.append(potential_run_dt)

            # 2. 决定下一次运行时间
            if possible_runs_today:
                next_run_time = min(possible_runs_today)
            else:
                tomorrow = now + datetime.timedelta(days=1)
                first_run_tomorrow = None
                for hour in range(start_time.hour, end_time.hour + 1):
                    for minute in target_minutes:
                         potential_dt = tomorrow.replace(hour=hour, minute=minute, second=0, microsecond=0)
                         if start_time <= potential_dt.time() <= end_time:
                             first_run_tomorrow = potential_dt
                             break 
                    if first_run_tomorrow:
                        break
                next_run_time = first_run_tomorrow

            # --- 执行休眠并等待 ---
            sleep_seconds = (next_run_time - now).total_seconds()
            
            print(f"\n本轮调度计算完毕。")
            print(f"下一次运行时间: {next_run_time.strftime('%Y-%m-%d %H:%M:%S')}")
            if sleep_seconds > 0:
                print(f"程序将暂停 {sleep_seconds:.0f} 秒...")
                time.sleep(sleep_seconds)

            # --- 休眠结束，执行任务 ---
            run_check_and_notify()

        except Exception as e:
            print(f"\n!!!!!! 发生未捕获的严重错误: {e} !!!!!!")
            send_ntfy_push(NTFY_TOPIC, "脚本严重错误", f"程序主循环发生崩溃: {e}")
            print("将在60秒后重新尝试调度...")
            time.sleep(60)
