# This really ony required a single Python file.
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from datetime import datetime
from urllib.parse import urlparse
import csv
import json
import os
import time


# STEP UNO: Get user to provide URL needed for scraping.
def URL_fromUser():
    print("'Welcome, my name is Webby :>'\n")
    print("'I am your friendly everyday data scraper, I can gather data from any website you desire...'\n")
    URL = input("Enter the URL you want me to scrape = ").strip()

    domain = urlparse(URL).netloc
    dataSetName = input(f"Enter the name of the dataset for {domain} = ").strip()
    if not dataSetName:
        dataSetName = domain

    pages = input("Enter the number of pages to scrape (default is 1) = ").strip()
    if not pages:
        pages = 1
    else:
        pages = int(pages)

    maxPagez = pages    
    return URL, dataSetName, maxPagez

# STEP DOS: Defining fields as dataset columns are generically defined by user.
def definingFields():
   print("\nHOW TO FIND SELECTORS ==>")
   print("Right-click any element on the page → Inspect")
   print("Right-click the highlighted HTML → Copy → Copy selector\n")

   container = input("Container selector (the repeating card/row):\n> ").strip()
   print()
   fields = {}

   print("Now define your fields. Type 'done' when finished.\n")
   while True:
        field = input("Field name =  ").lower().strip()

        if field in ['stop', 'done', 'exit', 'enough', 'halt', 'finish', 'end']:
            if not fields:
                print("WARNING: Add at least one field!\n")
                continue
            break

        if field:
            selector = input(f"CSS selector for '{field}':\n ").strip()
            attr = input(f"Attribute (Enter for text) or e.g. 'href', 'src', 'title' =\n-> ").strip()
            fields[field] = {"selector": selector, "attribute": attr if attr else None}
            print(f"{field.upper()} was added to dataset-to-be-created!\n")

   return container, fields

# STEP TRES: Handle multiple page web-scraping (If that happens, It's still a case :P)
def dealWithMultiplePages(driver):
    next_selectorz = ["li.next a", "a[rel='next']", "a.next","[class*= 'next'] a", "[aria-label='Next page']", "button[aria-label='Next page']",
        ".pagination a:last-child"]
    
    for s in next_selectorz:
        try:
            btn = driver.find_element(By.CSS_SELECTOR, s)
            if btn.is_displayed() and btn.is_enabled():
                print("Next button found automatically :D")
                return btn
        except:
            continue

    print("ERROR! Couldn't auto-detect the next button.")
    custom = input("Paste the Next button selector (or Enter to stop):\n> ").strip()

    if custom:
        try:
            btn = driver.find_element(By.CSS_SELECTOR, custom)
            return btn
        except:
            print("That selector didn't work either :<")
            return None
    return None    

# STEP CUATRO: Scraping
def ScrapeyTime(driver, container_selector, fields):
    recordz = []
    try:
        container = driver.find_elements(By.CSS_SELECTOR, container_selector)
        print(f"Found {len(container)} items to scrape :D")
         
        for c in container:
            record = {}
            for field, info in fields.items():
                try:
                    element = c.find_element(By.CSS_SELECTOR, info['selector'])
                    if info['attribute']:
                        val = element.get_attribute(info['attribute'])
                    else:
                        val = element.text    
                    record[field] = val if val else "N/A"

                except:
                    record[field] = "N/A"

        if any (val != "N/A" for val in record.values()):
            recordz.append(record)     

    except Exception as e:
        print(f"Error during scraping = {e}")

    return recordz

# STEP CINCO: Saving data to CSV & JSON
def saveCSV(data, FileName):
    if not data:
        print("Nothing to save, it's empty :<")
        return
    
    allKeys = []
    for d in data:
        for key in d:
            if key not in allKeys:
                allKeys.append(key)

    with open(FileName, "w", newline = "", encoding = "utf-8") as f:
        writer = csv.DictWriter(f, fieldnames = allKeys, extrasaction = "ignore")
        writer.writeheader()
        writer.writerows(data)

    print(f"CSV named {FileName} saved :>")
    


def saveJSON(data, FileName):
    if not data:
        print("Nothing here, hella empty :<")
        return
    
    with open(FileName, "w", encoding = "utf-8") as f:
        json.dump(data, f, indent = 2, ensure_ascii = False)

    print(f"JSON named {FileName} saved :>")


# STEP SEIS: Making main function that'll run all functions :>
def ignition():
    URL, datasetName, maxPagez = URL_fromUser()
    driver = webdriver.Chrome(service = Service(ChromeDriverManager().install()))
    wait = WebDriverWait(driver, 15)

    driver.get(URL)
    driver.maximize_window()
    print("I've opened the browser just for u, now inspect and then tell me what to scrape :|")
    time.sleep(3)

    container, fields = definingFields()
    allRecords = []
    currPage = 1

    try:
       while currPage <= maxPagez:
           print(f"scraping {currPage} / {maxPagez} ...")

           try:
               wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, container)))
           except:
               print("Container not found on this page, halting grind :<")
               break    
           
           pageRecords = ScrapeyTime(driver, container, fields)
           allRecords.extend(pageRecords)
           print(f"Running total = {len(allRecords)} records so far :>")
           if currPage < maxPagez:
                nextBtn = dealWithMultiplePages(driver)
                if nextBtn:
                    driver.execute_script("arguments[0].click();", nextBtn)
                    currPage += 1
                    time.sleep(3)
                else:
                    print("No next button found, stopping here :|")
                    break
           else:
                break
            
    finally:    
        driver.quit()

    if not allRecords:
        print("\nGot nothing :< Check your selectors and try again!")
        return

    for i, r in enumerate(allRecords, 1):
        r["id"] = i

    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M")
    slug = datasetName.lower().replace(" ", "_").replace(".", "_")
    csvFile  = f"{slug}_{timestamp}.csv"
    jsonFile = f"{slug}_{timestamp}.json"    

    print("Saving your data....")
    saveCSV(allRecords, csvFile)
    saveJSON(allRecords, jsonFile)

    print("*~*~*~*~*~*~*~*~*~*~*~*~*~*~*~*~*~*~*~*~*")
    for r in allRecords[:3]:
        for key, value in r.items():
            val_str = str(value)[:80] + "..." if len(str(value)) > 80 else str(value)
            print(f"  {key:<15} = {val_str}")
        print("*~*~*~*~*~*~*~*~*~*~*~*~*~*~*~*~*~*~*~*~*")
    print(f"ALL DONE!\nCSV ==> {csvFile} &\nJSON ==> {jsonFile}\n")


ignition()    
# LETS GO IT RUNS :DDDDDDDDDDDDDDDDDD
# We be dunking like Tim Duncan
# We be dribbling like Steve Nash 
# Fly like a butterfly, sting like a bee or whatever Muhammad Ali said.