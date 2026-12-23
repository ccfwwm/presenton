import { redirect } from "next/navigation";
import AuthGate from "@/components/Auth/AuthGate";
import Home from "@/components/Home";
import { ConfigurationInitializer } from "./ConfigurationInitializer";
import { isAuthDisabled } from "@/utils/auth";
import { getServerAuthStatus } from "@/utils/serverAuth";

const page = async () => {
    if (isAuthDisabled()) {
        return (
            <ConfigurationInitializer>
                <Home />
            </ConfigurationInitializer>
        );
    }

    const status = await getServerAuthStatus();
    if (status.configured && status.authenticated) {
        return (
            <ConfigurationInitializer>
                <Home />
            </ConfigurationInitializer>
        );
    }

    if (process.env.SUB2API_ORIGIN) {
        if (!status.available) return <p>认证服务暂时不可用，请稍后刷新页面。</p>;
        redirect("/api/v1/auth/sub2api/start");
    }
    return <AuthGate />;
};

export default page;
