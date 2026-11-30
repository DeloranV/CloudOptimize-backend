from time import sleep
from typing import Any
import requests, json
from abc import ABC, abstractmethod
import cloud_service_model
import aws_mappings, azure_mappings
import project_enums

EC2_ALL_REGIONS_LIST_URL = "https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonEC2/current/region_index.json"

def get_azure_oauth_token() -> str:
    url = f"https://login.microsoftonline.com/{TENANT}/oauth2/v2.0/token"
    req = requests.post(url,
                        headers={'Content-Type': 'application/x-www-form-urlencoded'},
                        data=f'client_id={CLIENT_ID}&scope={SCOPE}&client_secret={CLIENT_SECRET}&grant_type={GRANT_TYPE}')
    json_response = req.json()
    return json_response['access_token']

def fetch_api(url: str, headers: dict | None = None) -> dict:
    # print("Parsing url", url)  # TODO logging
    req = requests.get(url, headers=headers)
    return req.json()

def get_available_aws_regions() -> list[str]:
    regions_table = list()
    regions = fetch_api(EC2_ALL_REGIONS_LIST_URL)
    for region in regions["regions"].values():
        if region['regionCode'].count('-') == 2: regions_table.append(region['regionCode'])
    return regions_table

def in_collection(value: str, in_collection: list[str]) -> bool:
    return value.lower() in [elem.lower() for elem in in_collection]

def has_substr(value: str, substr_collection: list[str]) -> bool:
    for substr in substr_collection:
        if value.lower().find(substr.lower()) != -1: return True
    return False

class CloudServiceParser(ABC):
    def __init__(self, regions: list[str]):
        self.regions = regions

    @abstractmethod
    def parse_vm_data(self) -> list[cloud_service_model.VirtualMachineOffer]: pass
    @abstractmethod
    def parse_lb_data(self) -> list[cloud_service_model.LoadBalancerOffer]: pass

class AwsServiceParser(CloudServiceParser):
    _unsupported_instance_families = ["Machine Learning ASIC Instances", "FPGA Instances", "Media Accelerator Instances"]
    _supported_product_families = ["Compute Instance"]
    _unsupported_tenancies = ["Host"]
    _supported_preinstalled_sw = ["NA"]
    _supported_capacity_status = ["Used"]
    _supported_license_model = ["No License required"]
    _supported_operating_systems = ["Windows", "Linux"]
    _unsupported_market_options = ["CapacityBlock"]
    _unsupported_description_substrings = ["BYOL", "Capacity Block", "Reservation", "Dedicated Host"]

    @staticmethod
    def _filter_unused_vms(vm_data: dict[str, Any]) -> dict[str, Any]:
        filtered_vms = {'products': dict(), 'terms': {'OnDemand': dict(), 'Reserved': dict()}}
        for sku, vm in vm_data["products"].items():
            if not vm.get('productFamily'): continue
            if not in_collection(vm["productFamily"], AwsServiceParser._supported_product_families): continue
            attributes = vm['attributes']
            if not attributes.get('instanceFamily'): continue
            if in_collection(attributes['instanceFamily'], AwsServiceParser._unsupported_instance_families): continue
            if in_collection(attributes['tenancy'], AwsServiceParser._unsupported_tenancies): continue
            if not in_collection(attributes['preInstalledSw'], AwsServiceParser._supported_preinstalled_sw): continue
            if not in_collection(attributes['capacitystatus'], AwsServiceParser._supported_capacity_status): continue
            if not in_collection(attributes['licenseModel'], AwsServiceParser._supported_license_model): continue
            if not in_collection(attributes['operatingSystem'], AwsServiceParser._supported_operating_systems): continue
            if in_collection(attributes['marketoption'], AwsServiceParser._unsupported_market_options): continue
            filtered_vms ['products'][sku] = vm

            for term_code, term in vm_data["terms"]["OnDemand"][sku].items():
                if len(list(term["priceDimensions"].values())) > 1: print("More than one on-demand offer for", sku) 	# TODO should be logged
                description = list(term["priceDimensions"].values())[0]["description"]
                if has_substr(description, AwsServiceParser._unsupported_description_substrings): continue
                filtered_vms['terms']['OnDemand'][sku] = dict()
                filtered_vms['terms']['OnDemand'][sku][term_code] = term

            for term_code, term in vm_data["terms"]["Reserved"].get(sku, {}).items():	# Some SKUs don't have reserved terms
                description = list(term["priceDimensions"].values())[0]["description"]
                if has_substr(description, AwsServiceParser._unsupported_description_substrings): continue
                filtered_vms['terms']['Reserved'][sku] = dict()
                filtered_vms['terms']['Reserved'][sku][term_code] = term
        return filtered_vms

    _unsupported_lb_usage_types_substrings = ['-TS-']
    _supported_lb_usage_types = ["LoadBalancerUsage"]
    _supported_lb_operations = ['LoadBalancing:Network']

    @staticmethod
    def _filter_unused_lbs(lb_data: dict[str, Any]) -> dict[str, Any]:
        filtered = {'products': dict(), 'terms': dict()}
        for sku, lb in lb_data["products"].items():
            attributes = lb["attributes"]
            if has_substr(attributes["usagetype"], AwsServiceParser._unsupported_lb_usage_types_substrings): continue
            if not in_collection(attributes["operation"], AwsServiceParser._supported_lb_operations): continue
            if not has_substr(attributes["usagetype"], AwsServiceParser._supported_lb_usage_types): continue
            filtered["products"][sku] = lb
        filtered['terms'] = lb_data['terms']
        return filtered

    @staticmethod
    def parse_storage(storage_str: str):
        if not storage_str or storage_str.startswith("EBS"): return 0.0

        if storage_str.find('x') != -1:
            storage_split = storage_str.split('x')
            count = int(storage_split[0])
            memory_split = storage_split[1].split()
            if memory_split[0].find('GB') != -1:
                memory_split = memory_split[0].split('GB')[0]
                memory = int(memory_split)
            else:
                memory = int(memory_split[0])
            return count * memory
        elif storage_str.find('X') != -1:
            storage_split = storage_str.split('X')
            count = int(storage_split[0])
            memory_split = storage_split[1].split()
            if memory_split[0].find('GB') != -1:
                memory_split = memory_split[0].split('GB')[0]
                memory = memory_split
            else:
                memory = int(memory_split[0])
            return count * memory
        else:
            storage_split = storage_str.split()
            return storage_split[0]

    @staticmethod
    def _convert_vm_to_model(service_data: dict[str, Any]) -> list[cloud_service_model.VirtualMachineOffer]:
        converted = list()
        for sku in service_data["products"].values():
            storage_val = AwsServiceParser.parse_storage(sku["attributes"]["storage"])
            clock_speed = sku["attributes"].get("clockSpeed")
            if clock_speed:
                clock_speed_split = clock_speed.split()
                if clock_speed_split[0] == "Up":
                    clock_speed = clock_speed_split[2]
                else:
                    clock_speed = clock_speed_split[0]
            virtual_machine_specs = cloud_service_model.VirtualMachineSpecs(
                instance_family=aws_mappings.instance_family_mapper[sku["attributes"]["instanceFamily"]],
                instance_name=sku["attributes"]["instanceType"],
                tenancy=aws_mappings.tenancy_mapper[sku["attributes"]["tenancy"]],
                vcpu=int(sku["attributes"]["vcpu"]),
                memory_gb=float(sku["attributes"]["memory"].split()[0]) if sku["attributes"]["memory"] else 0.0,
                storage_gb=storage_val,
                gpu_count=float(sku["attributes"].get("gpu", "0.0")),
                gpu_memory_gb=float(sku["attributes"].get("gpuMemory", "NA").split()[0]) if sku["attributes"].get(
                    "gpuMemory",
                    "NA") != "NA" else 0.0,
                cpu_model=sku["attributes"].get("physicalProcessor"),
                cpu_arch=sku["attributes"].get("processorArchitecture"),
                cpu_clock_spd=clock_speed,
                operating_system=aws_mappings.operating_system_mapper[sku["attributes"]["operatingSystem"]],
            )

            prices_list = list()
            for onDemandTerm in service_data["terms"]["OnDemand"][sku["sku"]].values():
                priceDimensionsZeroVal = list(onDemandTerm["priceDimensions"].values())[0]
                offer_term = cloud_service_model.OfferTerm(
                    provider_offer_code=onDemandTerm["offerTermCode"],
                    purchase_option=project_enums.PurchaseOptionEnum.ON_DEMAND,
                    hourly_rate=list(priceDimensionsZeroVal["pricePerUnit"].values())[0],
                )
                prices_list.append(offer_term)

            for reservedTerm in service_data["terms"]["Reserved"].get(sku["sku"], {}).values():
                hourly_rate = 0
                term_attributes = reservedTerm['termAttributes']
                if term_attributes['OfferingClass'] != "standard": continue
                if term_attributes['PurchaseOption'] == 'All Upfront':  # TODO should be case independent
                    for priceDimension in reservedTerm['priceDimensions'].values():
                        if priceDimension['description'] == 'Upfront Fee':  # TODO case independent too
                            if term_attributes['LeaseContractLength'].find('1') != -1:
                                hourly_rate = float(priceDimension['pricePerUnit']['USD']) / 8760
                            elif term_attributes['LeaseContractLength'].find('3') != -1:
                                hourly_rate = float(priceDimension['pricePerUnit']['USD']) / 26280
                elif term_attributes['PurchaseOption'] == 'Partial Upfront':
                    for priceDimension in reservedTerm['priceDimensions'].values():
                        if priceDimension['description'] == 'Upfront Fee':
                            if term_attributes['LeaseContractLength'].find('1') != -1:
                                hourly_rate += float(priceDimension['pricePerUnit']['USD']) / 8760
                            elif term_attributes['LeaseContractLength'].find('3') != -1:
                                hourly_rate += float(priceDimension['pricePerUnit']['USD']) / 26280
                        elif priceDimension['description'].find('reserved') != -1:
                            hourly_rate += float(priceDimension['pricePerUnit']['USD'])
                else:
                    for priceDimension in reservedTerm['priceDimensions'].values():
                        if priceDimension['description'].find('reserved') != -1:  #
                            hourly_rate = float(priceDimension['pricePerUnit']['USD'])

                Price = cloud_service_model.OfferTerm(
                    provider_offer_code=reservedTerm["offerTermCode"],
                    purchase_option=project_enums.PurchaseOptionEnum.RESERVED,
                    reserved_term_period=aws_mappings.reserved_term_period_mapper[
                        term_attributes['LeaseContractLength']],
                    reserved_upfront_variant=aws_mappings.reserved_upfront_variant_mapper[
                        term_attributes['PurchaseOption']],
                    hourly_rate=hourly_rate,  # TODO round to 5 numbers
                )
                prices_list.append(Price)

            virtual_machine_offer = cloud_service_model.VirtualMachineOffer(
                provider=project_enums.ProviderEnum.AWS,
                provider_sku=sku["sku"],
                provider_region=sku["attributes"]["regionCode"],
                continent=aws_mappings.continent_mapper[sku["attributes"]["regionCode"]],
                service_type=project_enums.ServiceTypeEnum.VIRTUAL_MACHINE,
                virtual_machine_specs=virtual_machine_specs,
                offer_terms=prices_list
            )
            converted.append(virtual_machine_offer)
        return converted

    @staticmethod
    def _convert_lb_to_model(service_data: dict[str, Any]) -> list[cloud_service_model.LoadBalancerOffer]:
        converted = list()
        for sku, lb in service_data["products"].items():
            term = list(service_data["terms"]["OnDemand"][sku].values())[0]  # TODO verify no more entries in terms for an LB
            offer_term = cloud_service_model.OfferTerm(
                provider_offer_code=term["offerTermCode"],
                purchase_option=project_enums.PurchaseOptionEnum.ON_DEMAND,
                hourly_rate=list(term["priceDimensions"].values())[0]["pricePerUnit"]["USD"]
                # TODO verify this is right - only one entry for LB
            )

            load_balancer_offer = cloud_service_model.LoadBalancerOffer(
                provider=project_enums.ProviderEnum.AWS,
                provider_sku=sku,
                provider_region=lb["attributes"]["regionCode"],
                continent=aws_mappings.continent_mapper[lb["attributes"]["regionCode"]],
                service_type=project_enums.ServiceTypeEnum.LOAD_BALANCER,
                load_balancer_name=lb["productFamily"],
                offer_term=offer_term
            )
            converted.append(load_balancer_offer)
        return converted

    def parse_vm_data(self) -> list[cloud_service_model.VirtualMachineOffer]:
        parsed = list()
        for region in self.regions:
            print("Fetching", region)
            vm_data = fetch_api(f"https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonEC2/current/{region}/index.json")
            print("Filtering", region)
            filtered = AwsServiceParser._filter_unused_vms(vm_data)
            print("Converting", region)
            converted = AwsServiceParser._convert_vm_to_model(filtered)
            parsed.extend(converted)
        return parsed

    def parse_lb_data(self) -> list[cloud_service_model.LoadBalancerOffer]:
        parsed = list()
        for region in self.regions:
            print("Fetching", region)
            vm_data = fetch_api(f"https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AWSELB/current/{region}/index.json")
            print("Filtering", region)
            filtered = AwsServiceParser._filter_unused_lbs(vm_data)
            print("Converting", region)
            converted = AwsServiceParser._convert_lb_to_model(filtered)
            parsed.extend(converted)
        return parsed


class AzureServiceParser(CloudServiceParser):
    def __init__(self, regions: list[str], bearer_token: str, subscription_id: str):
        super().__init__(regions)
        self.bearer_token = bearer_token
        self.subscription_id = subscription_id

    def _fetch_current_sku_api_version(self) -> str | None:
        version = fetch_api(f"https://management.azure.com/subscriptions/{self.subscription_id}/providers/Microsoft.Compute?api-version=2021-04-01",
                            {'Authorization': f'Bearer {self.bearer_token}'})
        for resource in version['resourceTypes']:
            if resource['resourceType'] == 'virtualMachines':
                return resource['apiVersions'][0]
        return None

    def _fetch_paginated_pricing_api(self, region) -> list[dict[str, Any]]:
        url = f"https://prices.azure.com/api/retail/prices?$filter=serviceName eq 'Virtual Machines' and armRegionName eq '{region}'"
        s = requests.Session()
        req = s.get(url)
        json_pages = list()
        page_num = 0
        last_next_page_link = str()
        while True:
            while req.status_code == 429:  # TODO this should be checked continuously + 400 is client error, this one can be actually fixed by retries ?
                retry_time = int(req.headers['Retry-After']) + 5
                print(f'Too many requests - waiting {retry_time} seconds')
                sleep(retry_time)
                req = s.get(last_next_page_link)
            page_num += 1
            print("Parsing page", page_num)
            json_resp: dict = req.json()
            json_pages.append(json_resp)
            if not json_resp.get('NextPageLink'):
                break
            else:
                last_next_page_link = json_resp['NextPageLink']
                req = s.get(last_next_page_link)
        return json_pages

    _supported_types = ["Consumption", "Reservation"]
    _unsupported_sku_name_substrings = ["Spot", "Low Priority", "LowPriority"]
    _unsupported_arm_sku_name_substrings = ["Promo"]
    _supported_resource_types = ['virtualMachines']

    def _filter_unused_vms(vm_data: dict[str, Any], pricing_data: list[dict[str, Any]]):
        filtered = {'products': dict(), 'terms': {'OnDemand': dict(), 'Reserved': dict()}}
        vm_capabilities_dict: dict[str, dict[str, Any]] = dict()
        for resource in vm_data["value"]:
            if not in_collection(resource['resourceType'], AzureServiceParser._supported_resource_types): continue
            vm_capabilities_dict[resource['name']] = {c["name"]: c["value"] for c in resource['capabilities']}
        for page in pricing_data:
            for item in page["Items"]:
                if not in_collection(item['type'], AzureServiceParser._supported_types): continue
                if has_substr(item['skuName'], AzureServiceParser._unsupported_sku_name_substrings): continue
                if has_substr(item['armSkuName'], AzureServiceParser._unsupported_arm_sku_name_substrings): continue
                if not vm_capabilities_dict.get(item["armSkuName"]): continue   # Standard_M32bs_v4 is in eastus offers but not skus
                if item['retailPrice'] == 0.0: continue
                associated_vm_capabilities = vm_capabilities_dict[item["armSkuName"]]
                os_type = 'Windows' if item['productName'].find('Windows') != -1 else 'Linux'
                # ID idea - armSkuName + armRegionName + os
                # ID should identify the VM but be offer term agnostic - both ondemand and reserved under one
                vm_custom_id = f"{item['armSkuName']}-{item['armRegionName']}-{os_type}"
                filtered['products'][vm_custom_id] = {
                    'vm_custom_id': vm_custom_id,
                    'armSkuName': item['armSkuName'],
                    'skuId': item['skuId'],
                    'skuName': item['skuName'],
                    'armRegionName': item['armRegionName'],
                    'vCPUs': associated_vm_capabilities['vCPUs'],
                    'MemoryGB': associated_vm_capabilities['MemoryGB'],
                    'GPUs': associated_vm_capabilities.get('GPUs', 0.0),
                    'CpuArchitectureType': associated_vm_capabilities['CpuArchitectureType'],
                    'productName': item['productName'],
                    'MaxResourceVolumeMB': associated_vm_capabilities.get('MaxResourceVolumeMB', '0.0'),
                    'NvmeDiskSizeInMiB': associated_vm_capabilities.get('NvmeDiskSizeInMiB', '0.0')
                }
                if item['type'].lower() == 'Consumption'.lower():
                    if not filtered['terms']['OnDemand'].get(vm_custom_id): filtered['terms']['OnDemand'][vm_custom_id] = list()
                    filtered['terms']['OnDemand'][vm_custom_id].append({
                        'skuId': item['skuId'],
                        'meterId': item['meterId'],
                        'retailPrice': item['retailPrice']
                    })
                elif item['type'].lower() == 'Reservation'.lower():
                    if not filtered['terms']['Reserved'].get(vm_custom_id): filtered['terms']['Reserved'][vm_custom_id] = list()
                    filtered['terms']['Reserved'][vm_custom_id].append({
                        'skuId': item['skuId'],
                        'meterId': item['meterId'],
                        'reservationTerm': item['reservationTerm'],
                        'retailPrice': item['retailPrice']
                    })
        return filtered

    @staticmethod
    def _convert_vm_to_model(service_data: dict[str, Any]) -> list[cloud_service_model.VirtualMachineOffer]:
        converted = list()
        for sku in service_data["products"].values():
            if not azure_mappings.instance_family_mapper_f(sku["armSkuName"]): continue
            virtual_machine_specs = cloud_service_model.VirtualMachineSpecs(
                instance_family=azure_mappings.instance_family_mapper_f(sku["armSkuName"]),
                instance_name=sku["armSkuName"],
                tenancy=azure_mappings.tenancy_mapper_f(sku["armSkuName"]),
                vcpu=int(sku["vCPUs"]),
                memory_gb=float(sku["MemoryGB"]),
                storage_gb=(float(sku['MaxResourceVolumeMB']) + float(sku['NvmeDiskSizeInMiB'])) / 1000,
                gpu_count=float(sku["GPUs"]),
                cpu_arch=sku["CpuArchitectureType"],
                operating_system=project_enums.OperatingSystemEnum.WINDOWS if sku['productName'].find('Windows') != -1 else project_enums.OperatingSystemEnum.LINUX
            )

            prices_list = list()
            for onDemandTerm in service_data["terms"]["OnDemand"][sku["vm_custom_id"]]:
                offer_term = cloud_service_model.OfferTerm(
                    provider_offer_code=onDemandTerm["meterId"],    # TODO
                    purchase_option=project_enums.PurchaseOptionEnum.ON_DEMAND,
                    hourly_rate=onDemandTerm["retailPrice"],
                )
                prices_list.append(offer_term)

            for reservedTerm in service_data["terms"]["Reserved"].get(sku["vm_custom_id"], []):
                hourly_rate = 0
                reservation_term = reservedTerm['reservationTerm']
                if reservation_term.find('5') != -1: continue   # Standard_ND96isr_H100_v5-eastus-Linux - there are also 5 yr offers!
                retail_price = reservedTerm['retailPrice']
                if reservation_term.find('1') != -1:
                    hourly_rate = float(retail_price) / 8760
                elif reservation_term.find('3') != -1:
                    hourly_rate = float(retail_price) / 26280

                Price = cloud_service_model.OfferTerm(
                    provider_offer_code=reservedTerm["meterId"],
                    purchase_option=project_enums.PurchaseOptionEnum.RESERVED,
                    reserved_term_period=project_enums.ReservedTermPeriodEnum.ONE_YEAR if reservation_term.find('1') != -1 else project_enums.ReservedTermPeriodEnum.THREE_YEARS,  # TODO mapping
                    reserved_upfront_variant=project_enums.ReservedUpfrontVariantEnum.NO_UPFRONT,
                    hourly_rate=hourly_rate,  # TODO round to 5 numbers
                )
                prices_list.append(Price)

                # TODO We add another time since no upfront and all upfront are the same
                Price = cloud_service_model.OfferTerm(
                    provider_offer_code=reservedTerm["meterId"],
                    purchase_option=project_enums.PurchaseOptionEnum.RESERVED,
                    reserved_term_period=project_enums.ReservedTermPeriodEnum.ONE_YEAR if reservation_term.find('1') != -1 else project_enums.ReservedTermPeriodEnum.THREE_YEARS,  # TODO mapping
                    reserved_upfront_variant=project_enums.ReservedUpfrontVariantEnum.ALL_UPFRONT,
                    hourly_rate=hourly_rate,  # TODO round to 5 numbers
                )
                prices_list.append(Price)

            virtual_machine_offer = cloud_service_model.VirtualMachineOffer(
                provider=project_enums.ProviderEnum.Azure,
                provider_sku=sku["vm_custom_id"],
                provider_region=sku["armRegionName"],
                continent=azure_mappings.continent_mapper[sku["armRegionName"].lower()],
                service_type=project_enums.ServiceTypeEnum.VIRTUAL_MACHINE,
                virtual_machine_specs=virtual_machine_specs,
                offer_terms=prices_list
            )
            converted.append(virtual_machine_offer)
        return converted

    @staticmethod
    def _filter_unused_lbs(lb_data: dict[str, Any]) -> dict[str, Any]:
        filtered = {"products": dict(), "terms": {"OnDemand": dict()}}
        for item in lb_data["Items"]:
            if item["meterName"].lower() != "Global Included LB Rules and Outbound Rules".lower(): continue
            new_meter_name = item["meterName"].replace(" ", "")
            new_product_name = item["productName"].replace(" ", "")
            vm_custom_id = f"{new_product_name}-{item['armRegionName']}-{new_meter_name}"
            filtered["products"][vm_custom_id] = {
                "vm_custom_id": vm_custom_id,
                "skuId": item["skuId"],
                "skuName": item["skuName"],
                "armRegionName": item["armRegionName"],
                "productName": item["productName"]
            }
            filtered["terms"]["OnDemand"][vm_custom_id] = {
                "skuId": item["skuId"],
                "meterId": item["meterId"],
                "retailPrice": item["retailPrice"]
            }
        return filtered

    @staticmethod
    def _convert_lb_to_model(service_data: dict[str, Any]) -> list[cloud_service_model.LoadBalancerOffer]:
        converted = list()
        for sku, lb in service_data["products"].items():
            term = service_data["terms"]["OnDemand"][sku]  # TODO verify no more entries in terms for an LB
            offer_term = cloud_service_model.OfferTerm(
                provider_offer_code=term["meterId"],
                purchase_option=project_enums.PurchaseOptionEnum.ON_DEMAND,
                hourly_rate=term["retailPrice"]
                # TODO verify this is right - only one entry for LB
            )

            load_balancer_offer = cloud_service_model.LoadBalancerOffer(
                provider=project_enums.ProviderEnum.Azure,
                provider_sku=sku,
                provider_region=lb["armRegionName"],
                continent=azure_mappings.continent_mapper[lb["armRegionName"]],
                service_type=project_enums.ServiceTypeEnum.LOAD_BALANCER,
                load_balancer_name=lb["productName"],
                offer_term=offer_term
            )
            converted.append(load_balancer_offer)
        return converted


    def parse_vm_data(self) -> list[cloud_service_model.VirtualMachineOffer]:
        api_version = self._fetch_current_sku_api_version()
        parsed = list()
        for region in self.regions:
            print("Fetching VM data", region)
            vm_data = fetch_api(f"https://management.azure.com/subscriptions/{self.subscription_id}/providers/Microsoft.Compute/skus?api-version={api_version}&$filter=location eq '{region}'",
                                {'Authorization': f'Bearer {self.bearer_token}'})
            print("Fetching pricing data", region)
            pricing_data = self._fetch_paginated_pricing_api(region)
            print("Filtering", region)
            filtered = AzureServiceParser._filter_unused_vms(vm_data, pricing_data)
            print("Converting", region)
            converted = AzureServiceParser._convert_vm_to_model(filtered)
            parsed.extend(converted)
        return parsed

    def parse_lb_data(self) -> list[cloud_service_model.LoadBalancerOffer]:
        print("Fetching load-balancer data")
        lb_data = fetch_api("https://prices.azure.com/api/retail/prices?$filter=serviceName eq 'Load Balancer' and armRegionName eq 'Global'")
        print("Filtering load-balancer data")
        filtered = AzureServiceParser._filter_unused_lbs(lb_data)
        print("Converting load-balancer data")
        converted = AzureServiceParser._convert_lb_to_model(filtered)
        return converted

def parse_aws_api(region):
    print("Parsing region", region)
    url = f"https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonEC2/current/{region}/index.json"
    req = requests.get(url, stream=True)
    with open(f"aws_data/{region}_EC2-Offers.json", "wb") as f:
        for chunk in req.iter_content(chunk_size=128):
            f.write(chunk)

def parse_aws_elb_api(region):
    print("Parsing ELB region", region)
    url = f"https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AWSELB/current/{region}/index.json"
    req = requests.get(url, stream=True)
    with open(f"aws_data/{region}_ELB-Offers.json", "wb") as f:
        for chunk in req.iter_content(chunk_size=128):
            f.write(chunk)

def _load_api_file(path: str) -> dict[str, Any]:
    aws_elb = dict()
    with open(path, "r") as f:
        aws_elb = json.load(f)
    return aws_elb

def load_ec2_api_file(region: str) -> dict[str, Any]:
    return _load_api_file(f'aws_data/{region}_EC2-Offers.json')

def load_elb_api_file(region: str) -> dict[str, Any]:
    return _load_api_file(f"aws_data/{region}_ELB-Offers.json")

def get_available_azure_regions(bearer_token: str) -> list[str]:
    regions_table = list()
    req = requests.get(
        url=f'https://management.azure.com/subscriptions/{SUBSCRIPTION_ID}/locations?api-version=2022-12-01',
        headers={'Authorization': f'Bearer {bearer_token}'}
    )
    json_form = req.json()
    for region in json_form["value"]:
        if (region['metadata']['regionType'] == 'Logical'
                or region['name'].find('stage') != -1
                or region['name'].find('euap') != -1
                or region['name'].find('stg') != -1
                or region['name'].find('jio') != -1): continue
        regions_table.append(region['name'])
    return regions_table

def get_current_azure_sku_api_version(bearer_token: str) -> str:
    url = f"https://management.azure.com/subscriptions/{SUBSCRIPTION_ID}/providers/Microsoft.Compute?api-version=2021-04-01"
    req = requests.get(url,
                       headers={'Authorization': f'Bearer {bearer_token}'})
    json_form = req.json()
    for resource in json_form['resourceTypes']:
        if resource['resourceType'] == 'virtualMachines':
            return resource['apiVersions'][0]

def parse_azure_sku_api(bearer_token: str, region, api_version):
    print("Parsing Azure SKU region", region, " and api version", api_version)
    url = f"https://management.azure.com/subscriptions/{SUBSCRIPTION_ID}/providers/Microsoft.Compute/skus?api-version={api_version}&$filter=location eq '{region}'"
    req = requests.get(url,
                       headers={'Authorization': f'Bearer {bearer_token}'})
    with open(f"azure_data/skus/{region}_VMs-SKUs.json", "w") as f:
        json.dump(req.json(), f, indent=4)
# The multiple JSON objects can be seen where each one has for example the next page link
# To fix it we need to either wrap the entire JSON in another {}
def parse_azure_pricing_api(region):
    print("Parsing Azure Pricing region", region)
    url = f"https://prices.azure.com/api/retail/prices?$filter=serviceName eq 'Virtual Machines' and armRegionName eq '{region}'"
    req = requests.get(url)
    json_pages = list()
    page_num = 0
    last_next_page_link = str()
    with open(f"azure_data/pricing/{region}_VMs-Offers.json", "w") as f:
        while True:
            if req.status_code == 429:	# TODO this should be checked continuously + 400 is client error, this one can be actually fixed by retries ?
                print('Too many requests - waiting 5 seconds')
                sleep(5)
                req = requests.get(last_next_page_link)
            page_num += 1
            print("Parsing page", page_num)
            json_resp: dict = req.json()
            json_pages.append(json_resp)
            if not json_resp.get('NextPageLink'): break
            else:
                last_next_page_link = json_resp['NextPageLink']
                req = requests.get(last_next_page_link)
        json.dump(json_pages, f, indent=4)

def parse_azure_lb_pricing():
    url = f"https://prices.azure.com/api/retail/prices?$filter=serviceName eq 'Load Balancer' and armRegionName eq 'Global'"
    req = requests.get(url)
    with open(f"azure_data/pricing/eastus-LB-Offers.json", "w") as f:
        json.dump(req.json(), f, indent=4)

if __name__ == "__main__":
    parse_azure_lb_pricing()