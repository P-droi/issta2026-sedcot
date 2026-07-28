#include<stdio.h>
#include<math.h>

int main() {
    long long n, k;
    scanf("%lld%lld", &n,&k);
  	long long ans=(k % 2 == 0)? (powl((n + k / 2) / k, 3) + powl(n / k, 3)):powl(n / k, 3);
    printf("%lld",ans);

    return 0;
}
