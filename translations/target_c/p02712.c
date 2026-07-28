#include <stdio.h>

int main(){
    long long int n;
    scanf("%lld",&n);
    long long int ans=0;
    for (int i = 1; i <=n ; ++i) {
        if(i%3!=0 && i%5!=0)ans+=i;
    }
    printf("%lld\n",ans);
}