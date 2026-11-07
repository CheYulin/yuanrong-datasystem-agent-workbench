#include <algorithm>
#include <cstdlib>
#include <iostream>
#include <string>
#include <vector>
#include "datasystem/utils/service_discovery.h"

std::string Quote(const std::string &value)
{
    std::string out = "\"";
    for (unsigned char c : value) {
        if (c == '"' || c == '\\') out += '\\';
        if (c < 32) out += '?';
        else out += static_cast<char>(c);
    }
    return out + "\"";
}

std::string Array(const std::vector<std::string> &values)
{
    std::string out = "[";
    for (size_t i = 0; i < values.size(); ++i) out += (i ? "," : "") + Quote(values[i]);
    return out + "]";
}

int main(int argc, char **argv)
{
    if (argc != 6) return 64;
    datasystem::CoordinatorServiceDiscoveryOptions options;
    options.serviceAddress = argv[1];
    options.clusterName = argv[2];
    options.hostIdEnvName = argv[3];
    options.affinityPolicy = datasystem::ServiceAffinityPolicy::PREFERRED_SAME_NODE;
    datasystem::CoordinatorServiceDiscovery discovery(options);
    auto status = discovery.Init();
    std::vector<std::string> same, other, expected{argv[4], argv[5]};
    if (status.IsOk()) status = discovery.GetAllWorkers(same, other, 1000);
    std::sort(same.begin(), same.end());
    std::sort(other.begin(), other.end());
    std::sort(expected.begin(), expected.end());
    auto all = same;
    all.insert(all.end(), other.begin(), other.end());
    std::sort(all.begin(), all.end());
    const char *host = std::getenv(argv[3]);
    bool ready = status.IsOk() && !discovery.GetHostId().empty()
        && host != nullptr && discovery.GetHostId() == host && same == expected && all == expected && other.empty();
    std::cout << "{\"schema_version\":1,\"kind\":\"public_coordinator_ready_membership\",\"ready\":"
              << (ready ? "true" : "false") << ",\"status\":" << Quote(status.ToString())
              << ",\"sdk_host_id\":" << Quote(discovery.GetHostId()) << ",\"same_host\":" << Array(same)
              << ",\"other\":" << Array(other) << ",\"expected\":" << Array(expected)
              << ",\"hash_ring_active_proven\":false}\n";
    return ready ? 0 : 2;
}
