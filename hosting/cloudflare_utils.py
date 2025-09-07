import requests

def add_a_record(domain_obj, subdomain_name, ip):
    zone_id = domain_obj.cloudflare_zone_id
    api_token = domain_obj.cloudflare_token
    full_name = f"{subdomain_name}.{domain_obj.domain}"

    headers = {
        "Authorization": f"Bearer {api_token}",
        "Content-Type": "application/json"
    }
    # পুরনো A রেকর্ড ডিলিট (যদি থাকে)
    list_url = f"https://api.cloudflare.com/client/v4/zones/{zone_id}/dns_records"
    params = {"type": "A", "name": full_name}
    resp = requests.get(list_url, headers=headers, params=params)
    if resp.ok:
        for rec in resp.json().get("result", []):
            del_url = f"https://api.cloudflare.com/client/v4/zones/{zone_id}/dns_records/{rec['id']}"
            requests.delete(del_url, headers=headers)

    # নতুন A রেকর্ড অ্যাড
    data = {
        "type": "A",
        "name": full_name,
        "content": ip,
        "ttl": 1,
        "proxied": False
    }
    create_url = f"https://api.cloudflare.com/client/v4/zones/{zone_id}/dns_records"
    resp = requests.post(create_url, headers=headers, json=data)
    if resp.ok:
        print(f"DEBUG: Cloudflare A record '{full_name}' added successfully. Response: {resp.status_code} {resp.text}")
    else:
        print(f"DEBUG: Cloudflare A record '{full_name}' failed. Status: {resp.status_code}, Response: {resp.text}")
    return resp.ok

# def delete_a_record(domain_obj, subdomain_name):
#     zone_id = domain_obj.cloudflare_zone_id
#     api_token = domain_obj.cloudflare_token
#     full_name = f"{subdomain_name}.{domain_obj.domain}"

#     headers = {
#         "Authorization": f"Bearer {api_token}",
#         "Content-Type": "application/json"
#     }
#     list_url = f"https://api.cloudflare.com/client/v4/zones/{zone_id}/dns_records"
#     params = {"type": "A", "name": full_name}
#     resp = requests.get(list_url, headers=headers, params=params)
#     if resp.ok:
#         for rec in resp.json().get("result", []):
#             del_url = f"https://api.cloudflare.com/client/v4/zones/{zone_id}/dns_records/{rec['id']}"
#             requests.delete(del_url, headers=headers)
