import pulp as pl
from cloud_service_model import VirtualMachineOffer, LoadBalancerOffer
from project_enums import ProviderEnum, ContinentEnum
from optimizer_model import OptimizationInput, OptimizationOutput, VirtualMachineProposition, LoadBalancerProposition, SolutionProposition
from typing import Any
from pydantic import BaseModel

class CandidateSet(BaseModel):
    provider: ProviderEnum
    provider_region: str
    continent: ContinentEnum
    virtual_machine_offers: list[VirtualMachineOffer]
    load_balancer_offer: LoadBalancerOffer

# instead of having the build_mip_problem and the conversion functions make_problem_dict stateless, maybe better to
# encapsulate them in a class like this. Going from MongoDbModel.VirtualMachineOffer to temporary optimizer dictionary
# with just SKU + relevant numeric parameters is fine because it reduces the amount of information, but if we were
# to make the reverse-conversion in another stateless, free function, then going from temporary optimizer dictionary
# back to MongoDbModel.VirtualMachineOffer would require adding back more information. Since the free function would be
# stateless, we would need to perform DB lookup to correlate the SKU from the dict with a fully-fledged VirtualMachineOffer.
# Encapsulating this into a class allows us to use state between the function calls, so we can pass the candidate set
# as VirtualMachineOffer and save them in the state of the class. Then, during reverse-conversion, we would have the
# initial VirtualMachineOffer details available in the state of this class, without the need for DB lookup. We can do
# this by some sort of mapper attribute maybe
# TODO optimizer output also has num_of_instances. Maybe we should return list of VirtualMachineProposiition
class CombinatorialOptimizer:
    def __init__(self, candidate_set: CandidateSet):
        self.load_balancer_offer = candidate_set.load_balancer_offer
        self.candidate_set_provider = candidate_set.provider
        self.candidate_set_provider_region = candidate_set.provider_region
        self.candidate_set_continent = candidate_set.continent
        self.optimizer_dict: dict[str, dict[str, Any]] = dict()
        self.sku_to_mongodb: dict[str, VirtualMachineOffer] = dict()
        for c in candidate_set.virtual_machine_offers:
            self.optimizer_dict[c.provider_sku] = {
                "vcpu": c.virtual_machine_specs.vcpu,
                "memory_gb": c.virtual_machine_specs.memory_gb,
                "storage_gb": c.virtual_machine_specs.storage_gb,
                "gpu_count": c.virtual_machine_specs.gpu_count,
                "gpu_memory_gb": c.virtual_machine_specs.gpu_memory_gb if c.virtual_machine_specs.gpu_memory_gb else 0.0,
                "hourly_rate": c.offer_terms[0].hourly_rate
            }
            self.sku_to_mongodb[c.provider_sku] = c

    def _build_mip_problem(self, input_data: OptimizationInput) -> (list[str], dict, pl.LpProblem):
        prob = pl.LpProblem("cluter_search", pl.LpMinimize)
        candidate_skus = [k for k in self.optimizer_dict.keys()]
        candidate_variables = prob.add_variable_dicts("candidate_variables",
                                                      candidate_skus,
                                                      lowBound=0,
                                                      cat=pl.LpInteger)
        prob += pl.lpSum(candidate_variables[c] * self.optimizer_dict[c]["hourly_rate"] for c in candidate_skus)
        prob += pl.lpSum(candidate_variables[c] for c in candidate_skus) >= 1, "at least 1 instance"
        prob += pl.lpSum(candidate_variables[c] *
                         self.optimizer_dict[c]["vcpu"]
                         for c in candidate_skus) >= input_data.min_vcpu, "vcpu"
        prob += pl.lpSum(candidate_variables[c] *
                         self.optimizer_dict[c]["memory_gb"]
                         for c in candidate_skus) >= input_data.min_memory_gb, "memory_gb"
        prob += pl.lpSum(candidate_variables[c] *
                         self.optimizer_dict[c]["storage_gb"]
                         for c in candidate_skus) >= input_data.min_storage_gb, "storage_gb"
        prob += pl.lpSum(candidate_variables[c] *
                         self.optimizer_dict[c]["gpu_count"]
                         for c in candidate_skus) >= input_data.min_gpu_count, "gpu_count"
        if input_data.min_gpu_memory_gb:
            prob += pl.lpSum(candidate_variables[c] *
                             self.optimizer_dict[c]["gpu_memory_gb"]
                             for c in candidate_skus) >= input_data.min_gpu_memory_gb, "gpu_memory_gb"
        if input_data.max_hourly_budget:
            prob += pl.lpSum(candidate_variables[c] *
                             self.optimizer_dict[c]["hourly_rate"]
                             for c in candidate_skus) <= input_data.max_hourly_budget, "hourly_rate"
        return candidate_skus, candidate_variables, prob

    def _result_to_solution_proposition(self,
                                               candidate_skus: list[str],
                                               candidate_variables: dict) -> SolutionProposition:
        virtual_machine_propositions: list[VirtualMachineProposition] = list()
        for c in candidate_skus:
            num_of_instances = int(pl.value(candidate_variables[c]))
            if num_of_instances == 0: continue
            virtual_machine_offer = self.sku_to_mongodb[c]
            virtual_machine_proposition = VirtualMachineProposition(
                provider_sku=virtual_machine_offer.provider_sku,
                num_of_instances=num_of_instances,
                subtotal_hourly_rate=num_of_instances * virtual_machine_offer.offer_terms[0].hourly_rate,
                virtual_machine_specs=virtual_machine_offer.virtual_machine_specs,
                offer_term=virtual_machine_offer.offer_terms[0]
            )
            virtual_machine_propositions.append(virtual_machine_proposition)
        load_balancer_proposition = LoadBalancerProposition(
            provider_sku=self.load_balancer_offer.provider_sku,
            subtotal_hourly_rate=self.load_balancer_offer.offer_term.hourly_rate,
            load_balancer_name=self.load_balancer_offer.load_balancer_name,
            offer_term=self.load_balancer_offer.offer_term
        )
        total_hourly_rate = load_balancer_proposition.subtotal_hourly_rate
        total_hourly_rate += sum(vm.subtotal_hourly_rate for vm in virtual_machine_propositions)
        solution_proposition = SolutionProposition(
            provider=self.candidate_set_provider,
            provider_region=self.candidate_set_provider_region,
            continent=self.candidate_set_continent,
            total_hourly_rate=total_hourly_rate,
            load_balancer_proposition=load_balancer_proposition,
            virtual_machine_propositions=virtual_machine_propositions
        )
        return solution_proposition

    def findOptimalSolution(self,
                            input_data: OptimizationInput) -> SolutionProposition:
        candidate_skus, candidate_variables, prob = self._build_mip_problem(input_data)
        prob.writeLP('test_prob.lp')
        solver1 = pl.HiGHS(
            msg=True,
            threads=1,  # Critical under concurrency: 1 thread per solve
            timeLimit=10.0,  # Hard cap per region so nothing can ever hang
            # gapRel=0.005,  # Optional: stop within 0.5% of optimal to avoid tail-end symmetry stalls
        )
        import math

        model_dict = prob.toDict()

        for con in model_dict.get("constraints", []):
            name = con.get("name")
            const = con.get("constant")
            if const is not None and (not math.isfinite(const) or abs(const) >= 1e9):
                print(f"[BAD RHS]   constraint={name} constant={const}")
            for term in con.get("coefficients", []):
                val = term["value"]
                if not math.isfinite(val) or abs(val) >= 1e9 or (val != 0 and abs(val) < 1e-9):
                    print(f"[BAD COEF]  constraint={name} var={term['name']} coef={val}")

        for var in model_dict.get("variables", []):
            for b_name in ("lowBound", "upBound"):
                b_val = var.get(b_name)
                if b_val is not None and (not math.isfinite(b_val) or abs(b_val) >= 1e9):
                    print(f"[BAD BOUND] var={var['name']} {b_name}={b_val}")
        result = prob.solve(solver1)

        solution_proposition = self._result_to_solution_proposition(candidate_skus, candidate_variables)
        return solution_proposition