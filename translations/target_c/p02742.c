#include <stdio.h>
 

int main(void) {
    unsigned long long  h,w;
    
    scanf("%llu%llu", &h, &w);

    if(h==1 || w==1) printf("1");
    else printf("%llu\n", (h*w+1)/2 );
    
    return 0;
}

