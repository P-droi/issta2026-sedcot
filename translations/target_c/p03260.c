#include <stdio.h>

main(){
    int a,b;
    scanf("%d%d",&a,&b);
    printf("%s",(a%2!=0 && b%2!=0)?"Yes":"No");
}
