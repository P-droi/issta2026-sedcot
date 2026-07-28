#include <stdio.h>

int main(){
    int i,n,count=0,tmp;
    scanf("%d",&n);
    for(i=1;i<=n;i++){
        scanf("%d",&tmp);
        if(i%2&&tmp%2)count++;
    }
    printf("%d\n",count);
    return 0;
}
